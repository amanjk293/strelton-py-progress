#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import statistics
import time

from strelton.observability.transport import Transport, TransportConfig

DSN_HOST = "http://127.0.0.1:9"


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, round((len(ordered) - 1) * q))
    return ordered[index]


def bench(events: int = 2000, workers: int = 4, max_queue: int = 100000) -> dict:
    transport = Transport(
        TransportConfig(
            endpoint=DSN_HOST + "/api/demo/envelope/",
            mode="thread",
            workers=workers,
            max_queue=max_queue,
            max_retries=0,
            timeout=0.05,
        )
    )
    latencies: list[float] = []
    try:
        for index in range(events):
            started = time.perf_counter()
            transport.send({"event_id": f"bench-{index}", "message": "x"})
            latencies.append((time.perf_counter() - started) * 1000.0)
    finally:
        transport.close(0.1)
    return {
        "events": events,
        "workers": workers,
        "p50_ms": round(_percentile(latencies, 0.50), 3),
        "p95_ms": round(_percentile(latencies, 0.95), 3),
        "p99_ms": round(_percentile(latencies, 0.99), 3),
        "mean_ms": round(statistics.fmean(latencies), 3) if latencies else 0.0,
        "max_ms": round(max(latencies), 3) if latencies else 0.0,
        "stats": transport.stats(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=2000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-p99-ms", type=float, default=10.0)
    args = parser.parse_args()
    result = bench(args.events, args.workers)
    result["ok"] = result["p99_ms"] <= args.max_p99_ms
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
