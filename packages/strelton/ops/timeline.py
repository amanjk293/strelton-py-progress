
from __future__ import annotations

import bisect
import threading
from typing import Any


class EventTimeline:
    def __init__(self, limit: int = 1000) -> None:
        self.limit = limit
        self._events: list[dict[str, Any]] = []
        self._times: list[float] = []
        self._lock = threading.Lock()

    def add(self, event: dict[str, Any], timestamp: float | None = None) -> None:
        moment = float(event.get("timestamp", 0.0) if timestamp is None else timestamp)
        with self._lock:
            index = bisect.bisect_right(self._times, moment)
            self._times.insert(index, moment)
            self._events.insert(index, event)
            del self._events[: max(0, len(self._events) - self.limit)]
            del self._times[: max(0, len(self._times) - self.limit)]

    def at(self, timestamp: float) -> list[dict[str, Any]]:
        with self._lock:
            index = bisect.bisect_right(self._times, timestamp)
            return list(self._events[:index])

    def between(self, start: float, end: float) -> list[dict[str, Any]]:
        with self._lock:
            left = bisect.bisect_left(self._times, start)
            right = bisect.bisect_right(self._times, end)
            return list(self._events[left:right])


__all__ = ["EventTimeline"]
