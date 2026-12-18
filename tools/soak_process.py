#!/usr/bin/env python3


from __future__ import annotations

import argparse
import contextlib
import gc
import json
import multiprocessing
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import strelton

_DSN_KEY = "bra_test_" + "a" * 24


class _SinkServer(ThreadingHTTPServer):
    count: Any


class _SinkHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
        server = cast(_SinkServer, self.server)
        with server.count.get_lock():
            server.count.value += 1
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, _format: str, *args: Any) -> None:
        return None


def _sink_main(port_conn: Any, count: Any) -> None:
    server = _SinkServer(("127.0.0.1", 0), _SinkHandler)
    server.count = count
    port_conn.send(int(server.server_address[1]))
    port_conn.close()
    try:
        server.serve_forever(poll_interval=0.05)
    finally:
        server.server_close()


def _memory() -> dict[str, float]:
    rss = peak = 0.0
    status = Path("/proc/self/status")
    if status.exists():
        for line in status.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                rss = float(line.split()[1]) / 1024.0
            elif line.startswith("VmHWM:"):
                peak = float(line.split()[1]) / 1024.0
    uss = 0.0
    rollup = Path("/proc/self/smaps_rollup")
    if rollup.exists():
        private = 0.0
        for line in rollup.read_text(encoding="utf-8").splitlines():
            if line.startswith(("Private_Clean:", "Private_Dirty:")):
                private += float(line.split()[1])
        uss = private / 1024.0
    return {
        "rss_mb": round(rss, 3),
        "peak_rss_mb": round(peak, 3),
        "uss_mb": round(uss, 3),
    }


def run(
    seconds: float,
    interval: float,
    max_growth_mb: float,
    max_threads: int,
) -> dict[str, Any]:
    context = multiprocessing.get_context("spawn")
    port_parent, port_child = context.Pipe(duplex=False)
    count = context.Value("L", 0)
    sink = context.Process(target=_sink_main, args=(port_child, count), daemon=True)
    sink.start()
    port_child.close()
    try:
        port = int(port_parent.recv())
    except EOFError:
        sink.join(timeout=1.0)
        return {
            "passed": False,
            "error": "sink process exited before reporting a port",
            "separate_sink": True,
        }
    finally:
        port_parent.close()

    events = 0
    peak_threads = 1
    error = ""
    initialized = False
    try:
        initialized = strelton.init(
            dsn=f"http://{_DSN_KEY}@127.0.0.1:{port}/api/1/envelope/",
            mode="thread",
            max_queue=10000,
        )
        for _ in range(20):
            strelton.capture_message("process soak warmup")
        gc.collect()
        baseline = _memory()
        baseline_threads = threading.active_count()
        started = time.monotonic()
        while time.monotonic() - started < seconds:
            strelton.capture_message(f"process soak {events}")
            events += 1
            peak_threads = max(peak_threads, threading.active_count())
            time.sleep(interval)
        strelton.flush(10.0)
        gc.collect()
        final = _memory()
        peak_threads = max(peak_threads, threading.active_count())
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        final = _memory()
        baseline = final
    finally:
        with contextlib.suppress(Exception):
            strelton.close(5.0)
        sink.terminate()
        sink.join(timeout=2.0)

    requests = int(count.value)
    growth = final["rss_mb"] - baseline["rss_mb"]
    uss_growth = final["uss_mb"] - baseline["uss_mb"]
    passed = (
        initialized
        and not error
        and events > 0
        and requests > 0
        and growth <= max_growth_mb
        and peak_threads <= max_threads
    )
    return {
        "passed": passed,
        "initialized": initialized,
        "separate_sink": True,
        "events": events,
        "sink_requests": requests,
        "delivered": requests,
        "seconds": round(seconds, 3),
        "error": error,
        "rss_baseline_mb": baseline["rss_mb"],
        "rss_final_mb": final["rss_mb"],
        "rss_peak_mb": final["peak_rss_mb"],
        "rss_growth_mb": round(growth, 3),
        "uss_baseline_mb": baseline["uss_mb"],
        "uss_final_mb": final["uss_mb"],
        "uss_growth_mb": round(uss_growth, 3),
        "baseline_threads": baseline_threads if events else 0,
        "peak_threads": peak_threads,
        "max_growth_mb": max_growth_mb,
        "max_threads": max_threads,
        "sink_pid": sink.pid,
        "producer_pid": os.getpid(),
    }



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-soak-process")
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--hours", type=float, default=0.0)
    parser.add_argument("--interval", type=float, default=0.01)
    parser.add_argument("--max-growth-mb", type=float, default=16.0)
    parser.add_argument("--max-threads", type=int, default=16)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    seconds = args.hours * 3600.0 if args.hours else args.seconds
    result = run(seconds, args.interval, args.max_growth_mb, args.max_threads)
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            f"process soak {'passed' if result['passed'] else 'failed'}: "
            f"{result['events']} events, {result['sink_requests']} sink requests, "
            f"RSS {result['rss_growth_mb']} MiB growth, "
            f"USS {result['uss_growth_mb']} MiB growth, "
            f"{result['peak_threads']} threads"
        )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
