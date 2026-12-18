from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .tenancy import Project, Tenant


class CloudMetadataStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS tenants ("
            "id TEXT PRIMARY KEY,"
            "name TEXT NOT NULL,"
            "region TEXT NOT NULL,"
            "plan TEXT NOT NULL,"
            "created_at REAL NOT NULL,"
            "status TEXT NOT NULL,"
            "admin_prefix TEXT NOT NULL,"
            "admin_hash TEXT NOT NULL UNIQUE)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS projects ("
            "id TEXT PRIMARY KEY,"
            "tenant_id TEXT NOT NULL,"
            "name TEXT NOT NULL,"
            "region TEXT NOT NULL,"
            "key_prefix TEXT NOT NULL,"
            "key_hash TEXT NOT NULL UNIQUE,"
            "created_at REAL NOT NULL,"
            "active INTEGER NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS audit ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "at REAL NOT NULL,"
            "actor TEXT NOT NULL,"
            "action TEXT NOT NULL,"
            "tenant_id TEXT NOT NULL,"
            "target TEXT NOT NULL,"
            "detail TEXT NOT NULL)"
        )
        self._db.commit()

    def save_tenant(self, tenant: Tenant) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO tenants "
                "(id, name, region, plan, created_at, status, admin_prefix, admin_hash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "name=excluded.name, region=excluded.region, plan=excluded.plan, "
                "status=excluded.status, admin_prefix=excluded.admin_prefix, "
                "admin_hash=excluded.admin_hash",
                (
                    tenant.id,
                    tenant.name,
                    tenant.region,
                    tenant.plan,
                    tenant.created_at,
                    tenant.status,
                    tenant.admin_prefix,
                    tenant.admin_hash,
                ),
            )
            self._db.commit()

    def load_tenants(self) -> list[Tenant]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, name, region, plan, created_at, status, "
                "admin_prefix, admin_hash FROM tenants ORDER BY id"
            ).fetchall()
        return [
            Tenant(
                id=str(row[0]),
                name=str(row[1]),
                region=str(row[2]),
                plan=str(row[3]),
                created_at=float(row[4]),
                status=str(row[5]),
                admin_prefix=str(row[6]),
                admin_hash=str(row[7]),
            )
            for row in rows
        ]

    def save_project(self, project: Project) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO projects "
                "(id, tenant_id, name, region, key_prefix, key_hash, created_at, active) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "name=excluded.name, region=excluded.region, "
                "key_prefix=excluded.key_prefix, key_hash=excluded.key_hash, "
                "active=excluded.active",
                (
                    project.id,
                    project.tenant_id,
                    project.name,
                    project.region,
                    project.key_prefix,
                    project.key_hash,
                    project.created_at,
                    1 if project.active else 0,
                ),
            )
            self._db.commit()

    def load_projects(self) -> list[Project]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, tenant_id, name, region, key_prefix, key_hash, "
                "created_at, active FROM projects ORDER BY id"
            ).fetchall()
        return [
            Project(
                id=str(row[0]),
                tenant_id=str(row[1]),
                name=str(row[2]),
                region=str(row[3]),
                key_prefix=str(row[4]),
                key_hash=str(row[5]),
                created_at=float(row[6]),
                active=bool(row[7]),
            )
            for row in rows
        ]

    def delete_tenant(self, tenant_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM projects WHERE tenant_id = ?", (tenant_id,))
            self._db.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))
            self._db.commit()

    def delete_project(self, tenant_id: str, project_id: str) -> None:
        with self._lock:
            self._db.execute(
                "DELETE FROM projects WHERE tenant_id = ? AND id = ?",
                (tenant_id, project_id),
            )
            self._db.commit()

    def record_audit(
        self,
        actor: str,
        action: str,
        tenant_id: str,
        target: str = "",
        detail: Optional[dict[str, Any]] = None,
        *,
        at: Optional[float] = None,
    ) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO audit (at, actor, action, tenant_id, target, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    time.time() if at is None else at,
                    actor,
                    action,
                    tenant_id,
                    target,
                    json.dumps(detail or {}, sort_keys=True, default=str),
                ),
            )
            self._db.commit()

    def list_audit(self, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.list_all_audit(limit, tenant_id=tenant_id)

    def list_all_audit(
        self,
        limit: int = 100,
        *,
        tenant_id: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        capped = max(0, min(limit, 1000))
        with self._lock:
            if tenant_id is None:
                rows = self._db.execute(
                    "SELECT id, at, actor, action, tenant_id, target, detail "
                    "FROM audit ORDER BY id DESC LIMIT ?",
                    (capped,),
                ).fetchall()
            else:
                rows = self._db.execute(
                    "SELECT id, at, actor, action, tenant_id, target, detail "
                    "FROM audit WHERE tenant_id = ? ORDER BY id DESC LIMIT ?",
                    (tenant_id, capped),
                ).fetchall()
        return [
            {
                "id": int(row[0]),
                "at": float(row[1]),
                "actor": str(row[2]),
                "action": str(row[3]),
                "tenant_id": str(row[4]),
                "target": str(row[5]),
                "detail": json.loads(row[6]),
            }
            for row in rows
        ]

    def close(self) -> None:
        with self._lock:
            self._db.close()

__all__ = ["CloudMetadataStore"]
