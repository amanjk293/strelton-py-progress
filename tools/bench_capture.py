#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))


def _sink(port_queue: mp.Queue[str], mode: str, delay: float) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or 0)
            self.rfile.read(length)
            if mode == "dead":
                time.sleep(60)
                return
            if delay:
                time.sleep(delay)
            status = 503 if mode == "reject" else 200
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}' if status == 200 else b'{"error":"down"}')

        def log_message(self, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port_queue.put(str(server.server_address[1]))
    server.serve_forever()


def _zero_loss(report: dict[str, Any]) -> bool:
    return (
        report.get("dropped", 0) == 0
        and report.get("rejected", 0) == 0
        and report.get("unaccounted", 0) == 0
        and report.get("pending", 0) == 0
    )


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    return values[min(len(values) - 1, int(q * (len(values) - 1)))]


def _run(
    *,
    mode: str,
    delay: float,
    workers: int,
    events: int,
    spool: bool,
    max_queue: int,
    transport_workers: int = 8,
    warmup: int | None = None,
    redaction_enabled: bool = True,
    flush_timeout: float = 0.2,
) -> dict[str, Any]:
    import strelton

    port_queue: mp.Queue[str] = mp.Queue()
    process = mp.Process(target=_sink, args=(port_queue, mode, delay), daemon=True)
    process.start()
    port = port_queue.get(timeout=10)
    key = "bra_test_" + "c" * 24
    dsn = f"http://{key}@127.0.0.1:{port}/1"
    batch_size = 64
    initialized = strelton.init(
        dsn=dsn,
        mode="thread",
        handler=lambda event: None,
        workers=transport_workers,
        max_queue=max_queue,
        spool_on_overflow=spool,
        batch_size=batch_size,
        redaction_enabled=redaction_enabled,
        client_reports=False,
        timeout=30.0 if mode == "dead" else 2.0,
        max_retries=0,
        dedupe_window=0,
        default_integrations=False,
    )
    if not initialized:
        process.terminate()
        raise RuntimeError("strelton.init returned False")

    warmup_count = warmup if warmup is not None else max_queue + transport_workers * 64 + 1000
    for index in range(warmup_count):
        strelton.capture_message(f"warm-{index}")

    per_thread = max(1, events // workers)
    latencies: list[float] = []
    guard = threading.Lock()
    barrier = threading.Barrier(workers)

    def worker(index: int) -> None:
        local: list[float] = []
        barrier.wait()
        for item in range(per_thread):
            started = time.perf_counter()
            strelton.capture_message(f"event-{index}-{item}")
            local.append((time.perf_counter() - started) * 1000.0)
        with guard:
            latencies.extend(local)

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    report = strelton.flush_report(flush_timeout)
    events_per_request = (
        round(report["delivered"] / report["batches"], 2) if report["batches"] else 0.0
    )
    zero_loss = _zero_loss(report)
    telemetry = strelton.get_telemetry()
    strelton.close(0.5)
    process.terminate()
    process.join(timeout=5)

    return {
        "mode": mode,
        "delay": delay,
        "workers": workers,
        "transport_workers": transport_workers,
        "events": len(latencies),
        "spool": spool,
        "max_queue": max_queue,
        "batch_size": batch_size,
        "redaction_enabled": redaction_enabled,
        "p50_ms": round(_percentile(latencies, 0.50), 3),
        "p95_ms": round(_percentile(latencies, 0.95), 3),
        "p99_ms": round(_percentile(latencies, 0.99), 3),
        "p999_ms": round(_percentile(latencies, 0.999), 3),
        "max_ms": round(max(latencies), 3),
        "mean_ms": round(statistics.fmean(latencies), 3),
        "delivered": report["delivered"],
        "rejected": report["rejected"],
        "dropped": report["dropped"],
        "drop_reasons": report["drop_reasons"],
        "pending": report["pending"],
        "queued": report["queued"],
        "in_flight": report["in_flight"],
        "balanced": report["balanced"],
        "unaccounted": report["unaccounted"],
        "lossless": report["lossless"],
        "batches": report["batches"],
        "full_batches": report["full_batches"],
        "partial_batches": report["partial_batches"],
        "partial_batch_reasons": report["partial_batch_reasons"],
        "batch_fill_ratio": report["batch_fill_ratio"],
        "events_per_request": events_per_request,
        "zero_loss": zero_loss,
        "concurrency_limit": report["concurrency_limit"],
        "accounting": telemetry["accounting"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=10_000)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()

    cases = [
        ("fast", 0.0, 8, False),
        ("fast", 0.0, 100, False),
        ("slow", 0.05, 8, False),
        ("slow", 0.05, 100, False),
        ("slow", 0.05, 100, True),
        ("dead", 60.0, 8, False),
        ("dead", 60.0, 100, False),
        ("dead", 60.0, 8, True),
        ("dead", 60.0, 100, True),
        ("reject", 0.0, 100, False),
    ]
    if args.quick:
        cases = cases[::2]
    results = []
    for mode, delay, workers, spool in cases:
        events = min(args.events, 3_000) if mode == "slow" else args.events
        result = _run(
            mode=mode,
            delay=delay,
            workers=workers,
            events=events,
            spool=spool,
            max_queue=1_000,
        )
        results.append(result)
        print(json.dumps(result, sort_keys=True), flush=True)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
