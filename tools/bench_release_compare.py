#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "tools" / "bench_release_worker.py"


def _run(version: str, args: argparse.Namespace) -> dict[str, Any]:
    command = [
        "uv",
        "run",
        "--isolated",
        "--no-project",
        "--with",
        f"strelton=={version}",
        "python",
        str(WORKER),
        "--events",
        str(args.events),
        "--workers",
        str(args.workers),
        "--transport-workers",
        str(args.transport_workers),
        "--batch-size",
        str(args.batch_size),
        "--max-queue",
        str(args.max_queue),
    ]
    if args.spool:
        command.append("--spool")
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=args.timeout,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"benchmark failed for {version}: {completed.stderr.strip()}")
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    if not isinstance(result, dict):
        raise RuntimeError(f"benchmark returned a non-object result for {version}")
    return result


def _summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    throughput = [run["throughput_per_s"] for run in runs]
    result = {
        "runs": len(runs),
        "throughput_median": round(statistics.median(throughput), 2),
        "throughput_min": round(min(throughput), 2),
        "throughput_max": round(max(throughput), 2),
        "peak_rss_median_kib": int(statistics.median(run["peak_rss_kib"] for run in runs)),
    }
    for key in ("p50_ms", "p95_ms", "p99_ms"):
        values = [run[key] for run in runs]
        result[f"{key}_median"] = round(statistics.median(values), 3)
        result[f"{key}_min"] = round(min(values), 3)
        result[f"{key}_max"] = round(max(values), 3)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--versions", nargs="+", default=["1.6.0", "1.6.1", "1.6.3"])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--events", type=int, default=5_000)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--transport-workers", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-queue", type=int, default=20_000)
    parser.add_argument("--spool", action="store_true")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    results: dict[str, Any] = {
        version: {"runs": [], "summary": {}} for version in args.versions
    }
    order_log: list[list[str]] = []
    for index in range(args.runs):
        order = list(args.versions) if index % 2 == 0 else list(reversed(args.versions))
        order_log.append(order)
        for version in order:
            run = _run(version, args)
            results[version]["runs"].append(run)
            print(
                f"round {index + 1}/{args.runs} {version}: "
                f"{run['throughput_per_s']:.2f}/s p95={run['p95_ms']:.3f}ms",
                file=sys.stderr,
                flush=True,
            )
    for version in args.versions:
        results[version]["summary"] = _summary(results[version]["runs"])

    payload = {
        "events": args.events,
        "workers": args.workers,
        "transport_workers": args.transport_workers,
        "batch_size": args.batch_size,
        "max_queue": args.max_queue,
        "spool": args.spool,
        "order": order_log,
        "results": results,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
