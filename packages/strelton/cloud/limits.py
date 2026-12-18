from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class _Bucket:
    tokens: float
    updated: float


class RateLimiter:
    def __init__(
        self,
        rate_per_second: int,
        *,
        burst: Optional[int] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self.rate = max(0, rate_per_second)
        self.burst = max(1, burst if burst is not None else self.rate or 1)
        self._clock = time.time if clock is None else clock
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = {}

    def allow(self, key: str, cost: int = 1) -> bool:
        if self.rate <= 0:
            return True
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=float(self.burst), updated=now)
                self._buckets[key] = bucket
            elapsed = max(0.0, now - bucket.updated)
            bucket.tokens = min(float(self.burst), bucket.tokens + elapsed * self.rate)
            bucket.updated = now
            if bucket.tokens < cost:
                return False
            bucket.tokens -= cost
            return True

    def retry_after(self, key: str) -> int:
        if self.rate <= 0:
            return 0
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return 0
            missing = max(0.0, 1.0 - bucket.tokens)
        return max(1, int(missing / self.rate) + 1)


__all__ = ["RateLimiter"]
