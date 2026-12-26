#!/usr/bin/env python3


from __future__ import annotations

import argparse
import contextlib
import gc
import json
import multiprocessing
import os
import statistics
import threading
import time
import tracemalloc
from datetime import datetime, timezone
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


def _sdk_bytes() -> int:
    snapshot = tracemalloc.take_snapshot()
    filtered = snapshot.filter_traces(
        (
            tracemalloc.Filter(True, "*packages/strelton/*"),
            tracemalloc.Filter(True, "*strelton/*"),
        )
    )
    return sum(stat.size for stat in filtered.statistics("filename"))


def _slope_mb_per_hour(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    slope, _ = statistics.linear_regression(
        [point[0] for point in points], [point[1] for point in points]
    )
    return slope


def run(
    seconds: float,
    interval: float,
    max_growth_mb: float,
    max_threads: int,
    *,
    sample_seconds: float = 60.0,
    max_sdk_growth_mb: float = 8.0,
    sdk_slope_limit: float = 1.0,
    rss_slope_limit: float = 10.0,
    output: Path | None = None,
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
    samples: list[dict[str, Any]] = []
    sdk_points: list[tuple[float, float]] = []
    rss_points: list[tuple[float, float]] = []
    peak_sdk = 0.0
    baseline = _memory()
    baseline_sdk = 0.0
    final = baseline
    final_sdk = 0.0
    baseline_threads = 0
    try:
        initialized = strelton.init(
            dsn=f"http://{_DSN_KEY}@127.0.0.1:{port}/api/1/envelope/",
            mode="thread",
            max_queue=10000,
        )
        for _ in range(20):
            strelton.capture_message("process soak warmup")
        gc.collect()
        tracemalloc.start(5)
        baseline = _memory()
        baseline_sdk = _sdk_bytes() / (1024.0 * 1024.0)
        baseline_threads = threading.active_count()
        sdk_points.append((0.0, baseline_sdk))
        rss_points.append((0.0, baseline["rss_mb"]))
        started = time.monotonic()
        last_sample = started
        while time.monotonic() - started < seconds:
            strelton.capture_message(f"process soak {events}")
            events += 1
            peak_threads = max(peak_threads, threading.active_count())
            now = time.monotonic()
            if now - last_sample >= sample_seconds:
                gc.collect()
                sdk_mb = _sdk_bytes() / (1024.0 * 1024.0)
                memory = _memory()
                stats = strelton.get_telemetry()["transport"]
                elapsed_hours = (now - started) / 3600.0
                samples.append(
                    {
                        "elapsed_seconds": round(now - started, 1),
                        "sdk_mb": round(sdk_mb, 4),
                        "rss_mb": memory["rss_mb"],
                        "uss_mb": memory["uss_mb"],
                        "events": events,
                        "pending": stats["pending"],
                        "queued": stats["queued"],
                        "in_flight": stats["in_flight"],
                        "dropped": stats["dropped"],
                        "rejected": stats["rejected"],
                        "balanced": stats["balanced"],
                    }
                )
                sdk_points.append((elapsed_hours, sdk_mb))
                rss_points.append((elapsed_hours, memory["rss_mb"]))
                peak_sdk = max(peak_sdk, sdk_mb)
                last_sample = now
            time.sleep(interval)
        strelton.flush(10.0)
        gc.collect()
        final = _memory()
        final_sdk = _sdk_bytes() / (1024.0 * 1024.0)
        elapsed_hours = (time.monotonic() - started) / 3600.0
        sdk_points.append((elapsed_hours, final_sdk))
        rss_points.append((elapsed_hours, final["rss_mb"]))
        peak_sdk = max(peak_sdk, final_sdk)
        peak_threads = max(peak_threads, threading.active_count())
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        final = _memory()
        baseline = final
        baseline_sdk = 0.0
        final_sdk = 0.0
    finally:
        with contextlib.suppress(Exception):
            tracemalloc.stop()
        with contextlib.suppress(Exception):
            strelton.close(5.0)
        sink.terminate()
        sink.join(timeout=2.0)

    requests = int(count.value)
    imbalanced = sum(1 for sample in samples if sample.get("balanced") is not True)
    dropped_final = samples[-1]["dropped"] if samples else 0
    growth = final["rss_mb"] - baseline["rss_mb"]
    uss_growth = final["uss_mb"] - baseline["uss_mb"]
    sdk_growth = final_sdk - baseline_sdk
    sdk_slope = _slope_mb_per_hour(sdk_points)
    rss_slope = _slope_mb_per_hour(rss_points)
    long_run = seconds >= 3600.0 and len(samples) >= 2
    passed = (
        initialized
        and not error
        and events > 0
        and requests > 0
        and growth <= max_growth_mb
        and sdk_growth <= max_sdk_growth_mb
        and peak_threads <= max_threads
        and imbalanced == 0
        and (not long_run or sdk_slope <= sdk_slope_limit)
        and (not long_run or rss_slope <= rss_slope_limit)
    )
    result = {
        "passed": passed,
        "initialized": initialized,
        "separate_sink": True,
        "measurement": "tracemalloc filtered to strelton frames; sink in separate process",
        "events": events,
        "sink_requests": requests,
        "delivered": requests,
        "balanced": imbalanced == 0,
        "imbalanced_samples": imbalanced,
        "dropped": dropped_final,
        "seconds": round(seconds, 3),
        "error": error,
        "rss_baseline_mb": baseline["rss_mb"],
        "rss_final_mb": final["rss_mb"],
        "rss_peak_mb": final["peak_rss_mb"],
        "rss_growth_mb": round(growth, 3),
        "rss_slope_mb_per_hour": round(rss_slope, 3),
        "uss_baseline_mb": baseline["uss_mb"],
        "uss_final_mb": final["uss_mb"],
        "uss_growth_mb": round(uss_growth, 3),
        "sdk_baseline_mb": round(baseline_sdk, 4),
        "sdk_final_mb": round(final_sdk, 4),
        "sdk_growth_mb": round(sdk_growth, 4),
        "sdk_peak_mb": round(peak_sdk, 4),
        "sdk_slope_mb_per_hour": round(sdk_slope, 4),
        "samples": samples,
        "baseline_threads": baseline_threads if events else 0,
        "peak_threads": peak_threads,
        "max_growth_mb": max_growth_mb,
        "max_sdk_growth_mb": max_sdk_growth_mb,
        "sdk_slope_limit": sdk_slope_limit,
        "rss_slope_limit": rss_slope_limit,
        "max_threads": max_threads,
        "sink_pid": sink.pid,
        "producer_pid": os.getpid(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2) + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-soak-process")
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--hours", type=float, default=0.0)
    parser.add_argument("--interval", type=float, default=0.01)
    parser.add_argument("--rate", type=float, default=None, help="events per second")
    parser.add_argument("--sample-seconds", type=float, default=60.0)
    parser.add_argument("--max-growth-mb", type=float, default=16.0)
    parser.add_argument("--max-sdk-growth-mb", type=float, default=8.0)
    parser.add_argument("--sdk-slope-limit", type=float, default=1.0)
    parser.add_argument("--rss-slope-limit", type=float, default=10.0)
    parser.add_argument("--max-threads", type=int, default=16)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    seconds = args.hours * 3600.0 if args.hours else args.seconds
    interval = 1.0 / args.rate if args.rate else args.interval
    result = run(
        seconds,
        interval,
        args.max_growth_mb,
        args.max_threads,
        sample_seconds=args.sample_seconds,
        max_sdk_growth_mb=args.max_sdk_growth_mb,
        sdk_slope_limit=args.sdk_slope_limit,
        rss_slope_limit=args.rss_slope_limit,
        output=args.output,
    )
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            f"process soak {'passed' if result['passed'] else 'failed'}: "
            f"{result['events']} events, {result['sink_requests']} sink requests, "
            f"SDK {result['sdk_growth_mb']} MiB growth "
            f"({result['sdk_slope_mb_per_hour']} MiB/h), "
            f"RSS {result['rss_growth_mb']} MiB growth, "
            f"USS {result['uss_growth_mb']} MiB growth, "
            f"{result['peak_threads']} threads"
        )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
