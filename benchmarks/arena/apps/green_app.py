from __future__ import annotations

import json
import os
import sys
import time
import warnings
from typing import Any


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write("ARENA " + json.dumps(payload) + "\n")
    sys.stdout.flush()


def main(argv: list[str]) -> int:
    import eventlet

    eventlet.monkey_patch(thread=True, time=True)
    import eventlet.tpool

    from benchmarks.arena import adapters, workload

    sdk = os.environ.get("ARENA_SDK", "strelton")
    dsn = os.environ["ARENA_DSN"]
    endpoint = os.environ.get("ARENA_ENDPOINT", "")
    iterations = int(os.environ.get("ARENA_ITERATIONS", "40"))
    mode = os.environ.get("ARENA_SDK_MODE", "thread")
    warnings.simplefilter("always")
    adapter = adapters.build(sdk)
    adapter.init(
        dsn,
        endpoint,
        {
            "release": "arena@1.0.0",
            "environment": "arena",
            "mode": mode,
            "dedupe_window": 0.0,
        },
    )
    plant = workload.PLANT_BY_ID["unhandled/ValueError"]
    gaps: list[float] = []
    stop = [False]

    def ticker() -> None:
        last = time.monotonic()
        while not stop[0]:
            eventlet.sleep(0.005)
            now = time.monotonic()
            gaps.append((now - last) * 1000.0)
            last = now

    eventlet.spawn(ticker)
    eventlet.sleep(0.05)
    latencies: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        try:
            workload.raise_plant(plant)
        except ValueError as exc:
            adapter.capture(exc, plant.payload())
        latencies.append((time.perf_counter() - started) * 1000.0)
    adapter.flush()
    eventlet.sleep(0.05)
    stop[0] = True
    latencies.sort()
    gaps.sort()
    _emit(
        {
            "green_mode": mode,
            "iterations": len(latencies),
            "p50_ms": latencies[len(latencies) // 2],
            "p99_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.99))],
            "worst_gap_ms": gaps[-1] if gaps else 0.0,
            "median_gap_ms": gaps[len(gaps) // 2] if gaps else 0.0,
            "gap_samples": len(gaps),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
