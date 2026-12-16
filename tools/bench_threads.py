#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import statistics
import threading
import time

from strelton.observability.transport import Transport, TransportConfig


def bench(events: int, threads: int) -> dict[str, float]:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:9/api/demo/envelope/",
            mode="thread",
            workers=2,
            max_queue=events * 2,
            max_retries=0,
            timeout=0.01,
        )
    )
    latencies: list[float] = []
    lock = threading.Lock()

    def work(count: int) -> None:
        local = []
        for index in range(count):
            started = time.perf_counter()
            transport.send({"event_id": f"{threading.get_ident()}-{index}", "message": "x"})
            local.append((time.perf_counter() - started) * 1000.0)
        with lock:
            latencies.extend(local)

    workers = [
        threading.Thread(target=work, args=(events // threads,))
        for _ in range(threads)
    ]
    started = time.perf_counter()
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    elapsed = time.perf_counter() - started
    transport.close(0.1)
    ordered = sorted(latencies)
    return {
        "events": len(ordered),
        "threads": threads,
        "wall_seconds": elapsed,
        "p50_ms": statistics.median(ordered),
        "p99_ms": ordered[min(len(ordered) - 1, int(len(ordered) * 0.99))],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=10000)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(bench(args.events, args.threads), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
