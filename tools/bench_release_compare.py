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
    return json.loads(completed.stdout.strip().splitlines()[-1])


def _summary(runs: list[dict[str, Any]]) -> dict[str, Any]:
    throughput = [run["throughput_per_s"] for run in runs]
    return {
        "runs": len(runs),
        "throughput_median": round(statistics.median(throughput), 2),
        "throughput_min": round(min(throughput), 2),
        "throughput_max": round(max(throughput), 2),
        "p50_median_ms": round(statistics.median(run["p50_ms"] for run in runs), 3),
        "p95_median_ms": round(statistics.median(run["p95_ms"] for run in runs), 3),
        "p99_median_ms": round(statistics.median(run["p99_ms"] for run in runs), 3),
        "peak_rss_median_kib": int(statistics.median(run["peak_rss_kib"] for run in runs)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--versions", nargs="+", default=["1.5.9", "1.6.0", "1.6.1", "1.6.2.post1"])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--events", type=int, default=5_000)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--spool", action="store_true")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    results: dict[str, Any] = {}
    for version in args.versions:
        runs = []
        for index in range(args.runs):
            run = _run(version, args)
            runs.append(run)
            print(
                f"{version} run {index + 1}/{args.runs}: "
                f"{run['throughput_per_s']:.2f}/s p95={run['p95_ms']:.3f}ms",
                file=sys.stderr,
                flush=True,
            )
        results[version] = {"runs": runs, "summary": _summary(runs)}

    print(
        json.dumps(
            {
                "events": args.events,
                "workers": args.workers,
                "spool": args.spool,
                "results": results,
            },
            indent=2,
            sort_keys=True,
        )
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(results, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
