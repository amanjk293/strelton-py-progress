from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional


class CloudEventStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS cloud_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "tenant_id TEXT NOT NULL,"
            "project_id TEXT NOT NULL,"
            "region TEXT NOT NULL,"
            "event_id TEXT NOT NULL,"
            "received REAL NOT NULL,"
            "payload TEXT NOT NULL,"
            "UNIQUE(tenant_id, project_id, event_id))"
        )
        self._db.commit()

    def put(
        self,
        tenant_id: str,
        project_id: str,
        region: str,
        event_id: str,
        event: dict[str, Any],
        *,
        received: Optional[float] = None,
    ) -> tuple[int, bool]:
        timestamp = time.time() if received is None else received
        payload = json.dumps(event, default=str, sort_keys=True)
        with self._lock:
            try:
                cursor = self._db.execute(
                    "INSERT INTO cloud_events "
                    "(tenant_id, project_id, region, event_id, received, payload) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (tenant_id, project_id, region, event_id, timestamp, payload),
                )
                self._db.commit()
                return int(cursor.lastrowid or 0), True
            except sqlite3.IntegrityError:
                row = self._db.execute(
                    "SELECT id FROM cloud_events "
                    "WHERE tenant_id = ? AND project_id = ? AND event_id = ?",
                    (tenant_id, project_id, event_id),
                ).fetchone()
                return int(row[0]) if row is not None else 0, False

    def exists(self, tenant_id: str, project_id: str, event_id: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM cloud_events "
                "WHERE tenant_id = ? AND project_id = ? AND event_id = ?",
                (tenant_id, project_id, event_id),
            ).fetchone()
        return row is not None

    def delete(self, tenant_id: str, project_id: str, event_id: str) -> None:
        with self._lock:
            self._db.execute(
                "DELETE FROM cloud_events "
                "WHERE tenant_id = ? AND project_id = ? AND event_id = ?",
                (tenant_id, project_id, event_id),
            )
            self._db.commit()

    def list(
        self,
        tenant_id: str,
        project_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        query = (
            "SELECT id, tenant_id, project_id, region, event_id, received, payload "
            "FROM cloud_events WHERE tenant_id = ?"
        )
        params: list[Any] = [tenant_id]
        if project_id is not None:
            query += " AND project_id = ?"
            params.append(project_id)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(0, min(limit, 1000)))
        with self._lock:
            rows = self._db.execute(query, params).fetchall()
        return [
            {
                "id": int(row[0]),
                "tenant_id": str(row[1]),
                "project_id": str(row[2]),
                "region": str(row[3]),
                "event_id": str(row[4]),
                "received_at": float(row[5]),
                "payload": json.loads(row[6]),
            }
            for row in rows
        ]

    def count(self, tenant_id: str, project_id: Optional[str] = None) -> int:
        query = "SELECT COUNT(*) FROM cloud_events WHERE tenant_id = ?"
        params: list[Any] = [tenant_id]
        if project_id is not None:
            query += " AND project_id = ?"
            params.append(project_id)
        with self._lock:
            row = self._db.execute(query, params).fetchone()
        return int(row[0]) if row is not None else 0

    def delete_tenant(self, tenant_id: str) -> int:
        with self._lock:
            cursor = self._db.execute(
                "DELETE FROM cloud_events WHERE tenant_id = ?", (tenant_id,)
            )
            self._db.commit()
            return int(cursor.rowcount)

    def delete_project(self, tenant_id: str, project_id: str) -> int:
        with self._lock:
            cursor = self._db.execute(
                "DELETE FROM cloud_events WHERE tenant_id = ? AND project_id = ?",
                (tenant_id, project_id),
            )
            self._db.commit()
            return int(cursor.rowcount)

    def purge_before(self, tenant_id: str, timestamp: float) -> int:
        with self._lock:
            cursor = self._db.execute(
                "DELETE FROM cloud_events WHERE tenant_id = ? AND received < ?",
                (tenant_id, timestamp),
            )
            self._db.commit()
            return int(cursor.rowcount)

    def close(self) -> None:
        with self._lock:
            self._db.close()


__all__ = ["CloudEventStore"]
