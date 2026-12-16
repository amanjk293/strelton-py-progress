import threading
from typing import Any


class Telemetry:
    _SHARDS = 16

    def __init__(self) -> None:
        self._locks = [threading.Lock() for _ in range(self._SHARDS)]
        self._counters: list[dict[str, int]] = [{} for _ in range(self._SHARDS)]
        self._drops: list[dict[str, int]] = [{} for _ in range(self._SHARDS)]

    @classmethod
    def _shard(cls) -> int:
        return threading.get_ident() & (cls._SHARDS - 1)

    def increment(self, name: str, amount: int = 1) -> None:
        if amount <= 0:
            return
        shard = self._shard()
        with self._locks[shard]:
            counters = self._counters[shard]
            counters[name] = counters.get(name, 0) + amount

    def drop(self, reason: str, amount: int = 1) -> None:
        if amount <= 0:
            return
        shard = self._shard()
        with self._locks[shard]:
            drops = self._drops[shard]
            drops[reason] = drops.get(reason, 0) + amount

    def snapshot(self) -> dict[str, Any]:
        counters: dict[str, int] = {}
        drops: dict[str, int] = {}
        for shard in range(self._SHARDS):
            with self._locks[shard]:
                for name, value in self._counters[shard].items():
                    counters[name] = counters.get(name, 0) + value
                for reason, value in self._drops[shard].items():
                    drops[reason] = drops.get(reason, 0) + value
        return {
            "counters": dict(sorted(counters.items())),
            "drops": dict(sorted(drops.items())),
            "dropped_total": sum(drops.values()),
        }

    def reset(self) -> None:
        for shard in range(self._SHARDS):
            with self._locks[shard]:
                self._counters[shard].clear()
                self._drops[shard].clear()


TELEMETRY = Telemetry()


def snapshot() -> dict[str, Any]:
    return TELEMETRY.snapshot()


def reset() -> None:
    TELEMETRY.reset()


__all__ = ["TELEMETRY", "Telemetry", "reset", "snapshot"]
