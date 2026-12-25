from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from benchmarks.arena import collector as arena_collector
from benchmarks.arena import decode as arena_decode
from benchmarks.arena import run as arena_run

DEFAULT_SDKS = (
    "strelton",
    "sentry",
    "rollbar",
    "bugsnag",
    "honeybadger",
    "elastic",
    "ddtrace",
    "otel",
)
_MESSAGE = re.compile(r"invalid literal for int\(\) with base 10")


def _matching(events: list[dict[str, Any]]) -> int:
    count = 0
    for event in events:
        blob = json.dumps(event, default=str)
        if _MESSAGE.search(blob):
            count += 1
    return count


def delivered(
    sdk: str,
    pins: dict[str, str],
    *,
    iterations: int,
    dedupe_window: float = 0.0,
) -> dict[str, Any]:
    python = arena_run.ensure_env(sdk, pins)
    with arena_collector.collect() as collector:
        code, _stdout, stderr = arena_run.spawn_app(
            sdk,
            python,
            "perf",
            collector,
            {
                "ARENA_ITERATIONS": str(iterations),
                "ARENA_DEDUPE_WINDOW": str(dedupe_window),
            },
        )
        records = collector.records()
    if code != 0:
        return {"error": stderr.strip().splitlines()[-1:] or ["failed"], "exit": code}
    events = arena_decode.decode(records, sdk, python)
    expected = max(20, iterations // 10) + iterations
    return {
        "exit": code,
        "captures": expected,
        "delivered": _matching(events),
    }


def measure(
    sdks: tuple[str, ...] = DEFAULT_SDKS,
    *,
    iterations: int = 100,
    window: float = 1.0,
) -> dict[str, Any]:
    pins = arena_run.load_pins()
    results: dict[str, Any] = {}
    for sdk in sdks:
        results[sdk] = delivered(sdk, pins, iterations=iterations)
    results["strelton+dedupe"] = delivered(
        "strelton", pins, iterations=iterations, dedupe_window=window
    )
    return {
        "schema": "strelton-dedupe-delivery/1",
        "iterations": iterations,
        "dedupe_window": window,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-arena-dedupe")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--window", type=float, default=1.0)
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--sdks", default=",".join(DEFAULT_SDKS))
    args = parser.parse_args(argv)
    sdks = tuple(name.strip() for name in args.sdks.split(",") if name.strip())
    result = measure(sdks, iterations=max(10, args.iterations), window=args.window)
    text = json.dumps(result, indent=2, sort_keys=True)
    print(text)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
