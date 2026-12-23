#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "packages", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return round(ordered[index], 4)


def _summary(samples: list[float], events: int, elapsed: float) -> dict[str, float]:
    return {
        "p50_ms": _percentile(samples, 0.50),
        "p95_ms": _percentile(samples, 0.95),
        "p99_ms": _percentile(samples, 0.99),
        "mean_ms": round(statistics.fmean(samples), 4) if samples else 0.0,
        "events_per_second": round(events / elapsed) if elapsed > 0 else 0,
    }


def measure_strelton(events: int) -> dict[str, float]:
    import strelton

    samples: list[float] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=lambda event: None,
    )
    started = time.perf_counter()
    try:
        for index in range(events):
            mark = time.perf_counter_ns()
            strelton.capture_exception(ValueError(f"benchmark {index}"))
            samples.append((time.perf_counter_ns() - mark) / 1_000_000.0)
        strelton.flush(5.0)
    finally:
        strelton.close(0.5)
    return _summary(samples, events, time.perf_counter() - started)


def measure_sentry(events: int) -> dict[str, float] | None:
    try:
        import sentry_sdk
        from sentry_sdk.transport import Transport
    except ImportError:
        return None

    class Discard(Transport):
        def capture_envelope(self, envelope: object) -> None:
            return None

    sentry_sdk.init(
        dsn="https://publickey@example.invalid/1",
        transport=Discard(),
        traces_sample_rate=0.0,
        default_integrations=False,
        auto_enabling_integrations=False,
    )
    samples: list[float] = []
    started = time.perf_counter()
    for index in range(events):
        mark = time.perf_counter_ns()
        sentry_sdk.capture_exception(ValueError(f"benchmark {index}"))
        samples.append((time.perf_counter_ns() - mark) / 1_000_000.0)
    sentry_sdk.flush(5.0)
    return _summary(samples, events, time.perf_counter() - started)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare capture overhead against sentry-sdk when it is installed."
    )
    parser.add_argument("--events", type=int, default=2000)
    args = parser.parse_args()
    report = {"events": args.events, "strelton": measure_strelton(args.events)}
    sentry = measure_sentry(args.events)
    if sentry is None:
        report["sentry_sdk"] = None
        report["note"] = "sentry-sdk not installed; comparison skipped"
    else:
        report["sentry_sdk"] = sentry
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
