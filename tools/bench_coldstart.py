#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = """
import time
started = time.perf_counter()
import strelton
imported = time.perf_counter()
strelton.init('https://bra_test_%s@localhost/1', dry_run=True)
initialised = time.perf_counter()
print(f'{imported - started:.6f} {initialised - imported:.6f}')
""" % ("f" * 24)


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * q))]


def bench(runs: int = 10) -> dict:
    imports: list[float] = []
    inits: list[float] = []
    env = dict(os.environ, PYTHONPATH=str(ROOT / "packages"))
    for _ in range(runs):
        result = subprocess.run(
            [sys.executable, "-c", CODE],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            check=True,
        )
        import_time, init_time = result.stdout.split()
        imports.append(float(import_time) * 1000.0)
        inits.append(float(init_time) * 1000.0)
    return {
        "runs": runs,
        "import_ms": {
            "p50": round(_percentile(imports, 0.5), 2),
            "p99": round(_percentile(imports, 0.99), 2),
        },
        "init_ms": {
            "p50": round(_percentile(inits, 0.5), 2),
            "p99": round(_percentile(inits, 0.99), 2),
        },
        "mean_import_ms": round(statistics.fmean(imports), 2),
        "mean_init_ms": round(statistics.fmean(inits), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--max-import-p99-ms", type=float, default=500.0)
    args = parser.parse_args()
    result = bench(args.runs)
    result["ok"] = result["import_ms"]["p99"] <= args.max_import_p99_ms
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
