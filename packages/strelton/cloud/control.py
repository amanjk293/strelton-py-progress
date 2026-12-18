from __future__ import annotations

import hashlib
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from .errors import (
    AuthenticationError,
    AuthorizationError,
    CloudError,
    RateLimitedError,
    RegionMismatchError,
)
from .limits import RateLimiter
from .metadata import CloudMetadataStore
from .plans import PLANS, plan_for
from .regions import all_regions, get_region, normalize_region
from .storage import CloudEventStore
from .tenancy import Project, Tenant, TenantRegistry


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class CloudControlPlane:
    def __init__(
        self,
        *,
        storage_path: str | Path = ":memory:",
        metadata_path: Optional[str | Path] = None,
        admin_token: Optional[str] = None,
        clock: Optional[Callable[[], float]] = None,
        rate_limit_per_second: int = 0,
        rate_limit_burst: Optional[int] = None,
    ) -> None:
        self._clock = time.time if clock is None else clock
        selected_metadata = metadata_path
        if selected_metadata is None:
            selected_metadata = (
                ":memory:" if str(storage_path) == ":memory:" else storage_path
            )
        self.metadata = CloudMetadataStore(selected_metadata)
        self.registry = TenantRegistry(clock=self._clock, store=self.metadata)
        self.events = CloudEventStore(storage_path)
        self._admin_token = admin_token or f"bra_sa_{secrets.token_urlsafe(24)}"
        self._admin_hash = _digest(self._admin_token)
        self._limiter = (
            RateLimiter(
                rate_limit_per_second,
                burst=rate_limit_burst,
                clock=self._clock,
            )
            if rate_limit_per_second > 0
            else None
        )
        self._ingest_lock = threading.Lock()

    @property
    def admin_token(self) -> str:
        return self._admin_token

    def is_global_admin(self, token: str) -> bool:
        return secrets.compare_digest(_digest(token), self._admin_hash)

    def create_tenant(
        self,
        admin_token: str,
        name: str,
        region: str,
        plan: str = "free",
    ) -> dict[str, Any]:
        self._require_global_admin(admin_token)
        selected = plan_for(plan)
        tenant, tenant_token = self.registry.create_tenant(
            name, region, selected.name
        )
        self.metadata.record_audit(
            "global-admin",
            "tenant.create",
            tenant.id,
            tenant.id,
            {"region": tenant.region, "plan": tenant.plan},
            at=self._clock(),
        )
        return {
            "ok": True,
            "tenant": tenant.to_dict(),
            "admin_token": tenant_token,
            "region": get_region(tenant.region).to_dict(),
        }

    def create_project(
        self,
        admin_token: str,
        tenant_id: str,
        name: str,
    ) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        project, project_key = self.registry.create_project(tenant.id, name)
        self.metadata.record_audit(
            self._actor(admin_token, tenant.id),
            "project.create",
            tenant.id,
            project.id,
            {"name": project.name},
            at=self._clock(),
        )
        return {
            "ok": True,
            "project": project.to_dict(),
            "api_key": project_key,
        }

    def list_projects(self, admin_token: str, tenant_id: str) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        projects = self.registry.projects_for(tenant.id)
        return {
            "ok": True,
            "tenant_id": tenant.id,
            "projects": [project.to_dict() for project in projects],
        }

    def tenant_snapshot(self, admin_token: str, tenant_id: str) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        snapshot = self.registry.snapshot(tenant.id)
        plan = plan_for(tenant.plan)
        snapshot["plan"] = plan.to_dict()
        snapshot["region"] = get_region(tenant.region).to_dict()
        snapshot["event_count"] = self.events.count(tenant.id)
        return {"ok": True, **snapshot}

    def ingest(
        self,
        api_key: str,
        event: dict[str, Any],
        *,
        region: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> dict[str, Any]:
        project = self.registry.authenticate_ingest(api_key)
        if project is None:
            raise AuthenticationError("invalid ingest key")
        if project_id is not None and project.id != project_id:
            raise AuthorizationError("ingest key does not match project path")
        tenant = self.registry.get_tenant(project.tenant_id)
        if tenant.status != "active":
            raise AuthorizationError("tenant is not active")
        if self._limiter is not None and not self._limiter.allow(project.id):
            raise RateLimitedError(
                "ingest rate limit exceeded",
                retry_after=self._limiter.retry_after(project.id),
            )
        selected_region = normalize_region(region) if region else tenant.region
        if selected_region != tenant.region:
            raise RegionMismatchError(
                f"tenant is pinned to {tenant.region}, not {selected_region}"
            )
        if not isinstance(event, dict) or not event:
            raise CloudError("event must be a non-empty object")
        raw_id = event.get("event_id") or event.get("id") or uuid.uuid4().hex
        event_id = str(raw_id)
        if len(event_id) > 200:
            raise CloudError("event_id is too long")
        with self._ingest_lock:
            if self.events.exists(tenant.id, project.id, event_id):
                return {
                    "ok": True,
                    "accepted": True,
                    "duplicate": True,
                    "event_id": event_id,
                    "tenant_id": tenant.id,
                    "project_id": project.id,
                    "region": tenant.region,
                }
            received = self._clock()
            row_id, _created = self.events.put(
                tenant.id,
                project.id,
                tenant.region,
                event_id,
                event,
                received=received,
            )
        return {
            "ok": True,
            "accepted": True,
            "duplicate": False,
            "event_id": event_id,
            "row_id": row_id,
            "tenant_id": tenant.id,
            "project_id": project.id,
            "region": tenant.region,
            "received_at": received,
        }

    def query_events(
        self,
        admin_token: str,
        tenant_id: str,
        *,
        project_id: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        if project_id is not None:
            project = self.registry.get_project(project_id)
            if project.tenant_id != tenant.id:
                raise AuthorizationError("project does not belong to tenant")
        items = self.events.list(tenant.id, project_id, limit)
        return {
            "ok": True,
            "tenant_id": tenant.id,
            "region": tenant.region,
            "events": items,
        }

    def audit(self, admin_token: str, tenant_id: str, limit: int = 100) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        return {
            "ok": True,
            "tenant_id": tenant.id,
            "entries": self.metadata.list_audit(tenant.id, limit),
        }

    def audit_global(
        self,
        admin_token: str,
        *,
        tenant_id: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        self._require_global_admin(admin_token)
        return {
            "ok": True,
            "tenant_id": tenant_id,
            "entries": self.metadata.list_all_audit(limit, tenant_id=tenant_id),
        }

    def export_tenant(self, admin_token: str, tenant_id: str) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        snapshot = self.registry.snapshot(tenant.id)
        events = self.events.list(tenant.id, limit=1000)
        self.metadata.record_audit(
            self._actor(admin_token, tenant.id),
            "tenant.export",
            tenant.id,
            tenant.id,
            {"event_count": len(events)},
            at=self._clock(),
        )
        return {
            "ok": True,
            "tenant": snapshot["tenant"],
            "projects": snapshot["projects"],
            "events": events,
            "audit": self.metadata.list_audit(tenant.id, 1000),
        }

    def delete_project(
        self,
        admin_token: str,
        tenant_id: str,
        project_id: str,
    ) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        project = self.registry.get_project(project_id)
        if project.tenant_id != tenant.id:
            raise AuthorizationError("project does not belong to tenant")
        deleted_events = self.events.delete_project(tenant.id, project.id)
        self.registry.delete_project(tenant.id, project.id)
        self.metadata.record_audit(
            self._actor(admin_token, tenant.id),
            "project.delete",
            tenant.id,
            project.id,
            {"deleted_events": deleted_events},
            at=self._clock(),
        )
        return {
            "ok": True,
            "tenant_id": tenant.id,
            "project_id": project.id,
            "deleted_events": deleted_events,
        }

    def delete_tenant(self, admin_token: str, tenant_id: str, confirm: str) -> dict[str, Any]:
        self._require_global_admin(admin_token)
        if confirm != tenant_id:
            raise CloudError("confirmation must match tenant id")
        tenant = self.registry.get_tenant(tenant_id)
        deleted_events = self.events.delete_tenant(tenant.id)
        self.registry.delete_tenant(tenant.id)
        self.metadata.record_audit(
            "global-admin",
            "tenant.delete",
            tenant.id,
            tenant.id,
            {"deleted_events": deleted_events},
            at=self._clock(),
        )
        return {
            "ok": True,
            "tenant_id": tenant.id,
            "deleted_events": deleted_events,
        }

    def purge_expired(self, admin_token: str) -> dict[str, Any]:
        self._require_global_admin(admin_token)
        cutoff_base = self._clock()
        deleted = 0
        tenants = 0
        for tenant in self.registry.all_tenants():
            plan = plan_for(tenant.plan)
            cutoff = cutoff_base - plan.retention_days * 86400
            count = self.events.purge_before(tenant.id, cutoff)
            if count:
                tenants += 1
                deleted += count
                self.metadata.record_audit(
                    "global-admin",
                    "tenant.purge",
                    tenant.id,
                    tenant.id,
                    {"deleted_events": count, "retention_days": plan.retention_days},
                    at=self._clock(),
                )
        return {
            "ok": True,
            "deleted_events": deleted,
            "tenants_affected": tenants,
        }

    def set_tenant_status(
        self,
        admin_token: str,
        tenant_id: str,
        status: str,
    ) -> dict[str, Any]:
        self._require_global_admin(admin_token)
        tenant = self.registry.set_tenant_status(tenant_id, status)
        self.metadata.record_audit(
            "global-admin",
            "tenant.status",
            tenant.id,
            tenant.id,
            {"status": status},
            at=self._clock(),
        )
        return {"ok": True, "tenant": tenant.to_dict()}

    def set_project_active(
        self,
        admin_token: str,
        tenant_id: str,
        project_id: str,
        active: bool,
    ) -> dict[str, Any]:
        tenant = self._require_tenant_access(admin_token, tenant_id)
        project = self.registry.get_project(project_id)
        if project.tenant_id != tenant.id:
            raise AuthorizationError("project does not belong to tenant")
        updated = self.registry.set_project_active(project.id, active)
        self.metadata.record_audit(
            self._actor(admin_token, tenant.id),
            "project.active",
            tenant.id,
            project.id,
            {"active": active},
            at=self._clock(),
        )
        return {"ok": True, "project": updated.to_dict()}

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "ready": True,
            "service": "strelton-cloud",
            "regions": [region.to_dict() for region in all_regions()],
            "tenants": self.registry.tenant_count(),
            "plans": {name: plan.to_dict() for name, plan in PLANS.items()},
            "rate_limit_per_second": (
                self._limiter.rate if self._limiter is not None else 0
            ),
        }

    def close(self) -> None:
        self.events.close()
        self.metadata.close()

    def _require_global_admin(self, token: str) -> None:
        if not token or not self.is_global_admin(token):
            raise AuthenticationError("global admin token required")

    def _require_tenant_access(self, token: str, tenant_id: str) -> Tenant:
        if token and self.is_global_admin(token):
            return self.registry.get_tenant(tenant_id)
        tenant = self.registry.authenticate_tenant_admin(token)
        if tenant is None:
            raise AuthenticationError("tenant admin token required")
        if tenant.id != tenant_id:
            raise AuthorizationError("tenant token does not match path tenant")
        return tenant

    def _actor(self, token: str, tenant_id: str) -> str:
        if token and self.is_global_admin(token):
            return "global-admin"
        return f"tenant:{tenant_id}"

    def project_for_key(self, api_key: str) -> Optional[Project]:
        return self.registry.authenticate_ingest(api_key)


__all__ = ["CloudControlPlane"]
