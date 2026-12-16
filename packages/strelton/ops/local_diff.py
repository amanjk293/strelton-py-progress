
from __future__ import annotations

import threading
from typing import Any


def diff(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for key, value in current.items():
        if key not in previous:
            changes[key] = {"change": "added", "value": value}
        elif previous[key] != value:
            changes[key] = {"change": "changed", "before": previous[key], "after": value}
    for key, value in previous.items():
        if key not in current:
            changes[key] = {"change": "removed", "value": value}
    return changes


class LocalHistory:
    def __init__(self, max_frames: int = 200) -> None:
        self.max_frames = max_frames
        self._history: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def record(self, key: str, locals_map: dict[str, Any]) -> dict[str, Any]:
        snapshot = {name: value for name, value in locals_map.items() if not name.startswith("__")}
        with self._lock:
            previous = self._history.get(key)
            self._history[key] = snapshot
            if len(self._history) > self.max_frames:
                self._history.pop(next(iter(self._history)))
        return {} if previous is None else diff(previous, snapshot)


__all__ = ["LocalHistory", "diff"]
