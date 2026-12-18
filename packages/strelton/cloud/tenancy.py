from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Callable, Optional

if TYPE_CHECKING:
    from .metadata import CloudMetadataStore

from .errors import NotFoundError
from .regions import normalize_region


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Tenant:
    id: str
    name: str
    region: str
    plan: str
    created_at: float
    status: str
    admin_prefix: str
    admin_hash: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "region": self.region,
            "plan": self.plan,
            "created_at": self.created_at,
            "status": self.status,
            "admin_prefix": self.admin_prefix,
        }


@dataclass(frozen=True)
class Project:
    id: str
    tenant_id: str
    name: str
    region: str
    key_prefix: str
    key_hash: str
    created_at: float
    active: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "region": self.region,
            "key_prefix": self.key_prefix,
            "created_at": self.created_at,
            "active": self.active,
        }


class TenantRegistry:
    def __init__(
        self,
        clock: Optional[Callable[[], float]] = None,
        store: Optional[CloudMetadataStore] = None,
    ) -> None:
        self._clock = time.time if clock is None else clock
        self._store = store
        self._lock = threading.RLock()
        self._tenants: dict[str, Tenant] = {}
        self._projects: dict[str, Project] = {}
        self._tenant_by_admin: dict[str, str] = {}
        self._project_by_key: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if self._store is None:
            return
        for tenant in self._store.load_tenants():
            self._tenants[tenant.id] = tenant
            self._tenant_by_admin[tenant.admin_hash] = tenant.id
        for project in self._store.load_projects():
            self._projects[project.id] = project
            self._project_by_key[project.key_hash] = project.id

    def create_tenant(
        self,
        name: str,
        region: str,
        plan: str,
        *,
        tenant_id: Optional[str] = None,
    ) -> tuple[Tenant, str]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("tenant name is required")
        region_code = normalize_region(region)
        token = f"bra_sa_{secrets.token_urlsafe(24)}"
        identifier = tenant_id or f"ten_{secrets.token_hex(8)}"
        with self._lock:
            if identifier in self._tenants:
                raise ValueError(f"tenant {identifier!r} already exists")
            tenant = Tenant(
                id=identifier,
                name=clean_name,
                region=region_code,
                plan=plan,
                created_at=self._clock(),
                status="active",
                admin_prefix=token[:12],
                admin_hash=_hash(token),
            )
            if self._store is not None:
                self._store.save_tenant(tenant)
            self._tenants[identifier] = tenant
            self._tenant_by_admin[tenant.admin_hash] = identifier
        return tenant, token

    def create_project(
        self,
        tenant_id: str,
        name: str,
        *,
        project_id: Optional[str] = None,
    ) -> tuple[Project, str]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("project name is required")
        key = f"bra_pub_{secrets.token_urlsafe(24)}"
        identifier = project_id or f"prj_{secrets.token_hex(8)}"
        with self._lock:
            tenant = self._tenants.get(tenant_id)
            if tenant is None:
                raise NotFoundError(f"tenant {tenant_id!r} not found")
            if identifier in self._projects:
                raise ValueError(f"project {identifier!r} already exists")
            project = Project(
                id=identifier,
                tenant_id=tenant_id,
                name=clean_name,
                region=tenant.region,
                key_prefix=key[:12],
                key_hash=_hash(key),
                created_at=self._clock(),
            )
            if self._store is not None:
                self._store.save_project(project)
            self._projects[identifier] = project
            self._project_by_key[project.key_hash] = identifier
        return project, key

    def get_tenant(self, tenant_id: str) -> Tenant:
        with self._lock:
            tenant = self._tenants.get(tenant_id)
        if tenant is None:
            raise NotFoundError(f"tenant {tenant_id!r} not found")
        return tenant

    def get_project(self, project_id: str) -> Project:
        with self._lock:
            project = self._projects.get(project_id)
        if project is None:
            raise NotFoundError(f"project {project_id!r} not found")
        return project

    def projects_for(self, tenant_id: str) -> tuple[Project, ...]:
        with self._lock:
            items = [
                project
                for project in self._projects.values()
                if project.tenant_id == tenant_id
            ]
        return tuple(sorted(items, key=lambda project: project.id))

    def authenticate_ingest(self, key: str) -> Optional[Project]:
        digest = _hash(key)
        with self._lock:
            identifier = self._project_by_key.get(digest)
            project = self._projects.get(identifier) if identifier else None
        if project is None or not project.active:
            return None
        return project

    def authenticate_tenant_admin(self, token: str) -> Optional[Tenant]:
        digest = _hash(token)
        with self._lock:
            identifier = self._tenant_by_admin.get(digest)
            tenant = self._tenants.get(identifier) if identifier else None
        if tenant is None or tenant.status != "active":
            return None
        return tenant

    def set_tenant_status(self, tenant_id: str, status: str) -> Tenant:
        if status not in {"active", "suspended", "closed"}:
            raise ValueError(f"unknown tenant status {status!r}")
        with self._lock:
            tenant = self._tenants.get(tenant_id)
            if tenant is None:
                raise NotFoundError(f"tenant {tenant_id!r} not found")
            updated = replace(tenant, status=status)
            if self._store is not None:
                self._store.save_tenant(updated)
            self._tenants[tenant_id] = updated
        return updated

    def set_project_active(self, project_id: str, active: bool) -> Project:
        with self._lock:
            project = self._projects.get(project_id)
            if project is None:
                raise NotFoundError(f"project {project_id!r} not found")
            updated = replace(project, active=active)
            if self._store is not None:
                self._store.save_project(updated)
            self._projects[project_id] = updated
        return updated

    def snapshot(self, tenant_id: str) -> dict[str, object]:
        tenant = self.get_tenant(tenant_id)
        projects = self.projects_for(tenant_id)
        return {
            "tenant": tenant.to_dict(),
            "projects": [project.to_dict() for project in projects],
        }

    def all_tenants(self) -> tuple[Tenant, ...]:
        with self._lock:
            return tuple(sorted(self._tenants.values(), key=lambda tenant: tenant.id))

    def delete_project(self, tenant_id: str, project_id: str) -> Project:
        with self._lock:
            project = self._projects.get(project_id)
            if project is None or project.tenant_id != tenant_id:
                raise NotFoundError(f"project {project_id!r} not found")
            if self._store is not None:
                self._store.delete_project(tenant_id, project_id)
            self._projects.pop(project_id, None)
            self._project_by_key.pop(project.key_hash, None)
        return project

    def delete_tenant(self, tenant_id: str) -> Tenant:
        with self._lock:
            tenant = self._tenants.get(tenant_id)
            if tenant is None:
                raise NotFoundError(f"tenant {tenant_id!r} not found")
            if self._store is not None:
                self._store.delete_tenant(tenant_id)
            self._tenants.pop(tenant_id, None)
            self._tenant_by_admin.pop(tenant.admin_hash, None)
            for identifier, project in list(self._projects.items()):
                if project.tenant_id == tenant_id:
                    self._projects.pop(identifier, None)
                    self._project_by_key.pop(project.key_hash, None)
        return tenant

    def tenant_count(self) -> int:
        with self._lock:
            return len(self._tenants)


__all__ = ["Project", "Tenant", "TenantRegistry"]
