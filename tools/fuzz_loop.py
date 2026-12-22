#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEST = "tests/test_fuzz_robustness.py"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-fuzz-loop")
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--test", default=DEFAULT_TEST)
    args = parser.parse_args(argv)
    if args.iterations < 1:
        parser.error("--iterations must be at least 1")

    for index in range(args.iterations):
        seed = args.seed + index
        env = os.environ.copy()
        env["STRELTON_FUZZ_SEED"] = str(seed)
        env["PYTHONPATH"] = os.pathsep.join(
            filter(None, ("packages", ".", env.get("PYTHONPATH", "")))
        )
        print(f"hostile loop {index + 1}/{args.iterations}: seed={seed}", flush=True)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", args.test],
            cwd=ROOT,
            env=env,
            check=False,
        )
        if result.returncode:
            print(f"hostile loop failed at seed {seed}", file=sys.stderr)
            return result.returncode
    print(f"hostile loop passed {args.iterations} iteration(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
