#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import resource
import statistics
import tempfile
import threading
import time
import tracemalloc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        self.rfile.read(length)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, fmt: str, *args: Any) -> None:
        return


def _percentile(values: list[float], quantile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(quantile * (len(ordered) - 1)))]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=5_000)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--transport-workers", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-queue", type=int, default=20_000)
    parser.add_argument("--warmup", type=int, default=500)
    parser.add_argument("--spool", action="store_true")
    args = parser.parse_args()

    import strelton

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    dsn = f"http://bra_test_{'b' * 24}@127.0.0.1:{server.server_address[1]}/1"
    options: dict[str, Any] = {
        "dsn": dsn,
        "mode": "thread",
        "handler": lambda event: None,
        "workers": args.transport_workers,
        "max_queue": args.max_queue,
        "batch_size": args.batch_size,
        "client_reports": False,
        "max_retries": 0,
        "timeout": 2.0,
    }
    if args.spool:
        options["queue_dir"] = tempfile.mkdtemp(prefix="strelton-bench-spool-")
    try:
        initialized = strelton.init(**options)
    except TypeError:
        options.pop("client_reports", None)
        initialized = strelton.init(**options)
    if not initialized:
        raise RuntimeError("strelton.init returned False")

    for index in range(args.warmup):
        strelton.capture_message(f"warm-{index}")

    per_worker = max(1, args.events // args.workers)
    latencies: list[float] = []
    guard = threading.Lock()
    barrier = threading.Barrier(args.workers)

    def worker(index: int) -> None:
        local: list[float] = []
        barrier.wait()
        for item in range(per_worker):
            started = time.perf_counter()
            strelton.capture_message(f"event-{index}-{item}")
            local.append((time.perf_counter() - started) * 1000.0)
        with guard:
            latencies.extend(local)

    tracemalloc.start()
    started = time.perf_counter()
    threads = [threading.Thread(target=worker, args=(index,)) for index in range(args.workers)]
    for item in threads:
        item.start()
    for item in threads:
        item.join()
    elapsed = time.perf_counter() - started
    _, peak_tracemalloc = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    report = strelton.flush_report(10.0)
    strelton.close(2.0)
    server.shutdown()
    server.server_close()
    thread.join(timeout=2.0)

    result = {
        "version": getattr(strelton, "__version__", "unknown"),
        "events": len(latencies),
        "workers": args.workers,
        "transport_workers": args.transport_workers,
        "batch_size": args.batch_size,
        "max_queue": args.max_queue,
        "spool": args.spool,
        "elapsed_s": round(elapsed, 4),
        "throughput_per_s": round(len(latencies) / elapsed, 2) if elapsed else 0.0,
        "p50_ms": round(_percentile(latencies, 0.50), 3),
        "p95_ms": round(_percentile(latencies, 0.95), 3),
        "p99_ms": round(_percentile(latencies, 0.99), 3),
        "mean_ms": round(statistics.fmean(latencies), 3) if latencies else 0.0,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "peak_tracemalloc_kib": int(peak_tracemalloc // 1024),
        "delivered": report.get("delivered", 0),
        "dropped": report.get("dropped", 0),
        "pending": report.get("pending", 0),
        "balanced": report.get("balanced"),
        "lossless": report.get("lossless"),
    }
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
