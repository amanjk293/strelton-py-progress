
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional


class SQLiteStorage:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "received REAL NOT NULL,"
            "project TEXT NOT NULL,"
            "payload TEXT NOT NULL)"
        )
        self._db.commit()

    def put(self, event: dict[str, Any], project: str = "default") -> int:
        with self._lock:
            cursor = self._db.execute(
                "INSERT INTO events (received, project, payload) VALUES (?, ?, ?)",
                (time.time(), project, json.dumps(event, default=str)),
            )
            self._db.commit()
            return int(cursor.lastrowid or 0)

    def list(self, project: Optional[str] = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT payload FROM events"
        params: list[Any] = []
        if project is not None:
            query += " WHERE project = ?"
            params.append(project)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self._db.execute(query, params).fetchall()
        return [json.loads(row[0]) for row in rows]

    def purge_before(self, timestamp: float) -> int:
        with self._lock:
            cursor = self._db.execute("DELETE FROM events WHERE received < ?", (timestamp,))
            self._db.commit()
            return int(cursor.rowcount)

    def count(self) -> int:
        with self._lock:
            row = self._db.execute("SELECT COUNT(*) FROM events").fetchone()
        return int(row[0])

    def close(self) -> None:
        with self._lock:
            self._db.close()


__all__ = ["SQLiteStorage"]
