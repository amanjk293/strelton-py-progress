#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "packages", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))


def _check(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": bool(ok), "detail": detail}


def _slow_p999_limit(dead_p999_ms: float) -> float:
    return max(0.25, dead_p999_ms * 5.0)


TARGET_P50_MS = 0.1
TARGET_EVENTS_PER_REQUEST = 50
DEAD_P999_LIMIT_MS = 0.25
TARGET_MAX_QUEUE = 200_000
TARGET_WARMUP = 1_000
HIGH_RATE_EVENTS = 20_000
HIGH_RATE_TRANSPORT_WORKERS = 16


def _target_checks(dead: dict[str, Any], slow_runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    slow_p50 = statistics.median(run["p50_ms"] for run in slow_runs)
    events_per_request = statistics.median(run["events_per_request"] for run in slow_runs)
    redaction = all(run["redaction_enabled"] for run in slow_runs)
    zero_loss = all(run["zero_loss"] for run in slow_runs)
    return [
        _check(
            "dead_sink_p50",
            dead["p50_ms"] < TARGET_P50_MS,
            f"p50={dead['p50_ms']} ms (limit {TARGET_P50_MS})",
        ),
        _check(
            "slow_sink_p50",
            slow_p50 < TARGET_P50_MS,
            f"median p50={slow_p50} ms (limit {TARGET_P50_MS})",
        ),
        _check(
            "slow_sink_events_per_request",
            events_per_request >= TARGET_EVENTS_PER_REQUEST,
            f"median={events_per_request} events/request (minimum {TARGET_EVENTS_PER_REQUEST})",
        ),
        _check(
            "slow_sink_redaction",
            redaction,
            f"redaction_enabled={redaction}",
        ),
        _check(
            "slow_sink_zero_loss",
            zero_loss,
            f"zero_loss={zero_loss}",
        ),
    ]


def _benchmark_gates(events: int) -> list[dict[str, Any]]:
    from bench_capture import _run

    checks: list[dict[str, Any]] = []
    dead = _run(
        mode="dead",
        delay=60.0,
        workers=100,
        events=events,
        spool=False,
        max_queue=1000,
    )
    checks.append(
        _check(
            "dead_sink_p999",
            dead["p999_ms"] < DEAD_P999_LIMIT_MS,
            f"p99.9={dead['p999_ms']} ms (limit {DEAD_P999_LIMIT_MS})",
        )
    )
    slow_runs = [
        _run(
            mode="slow",
            delay=0.05,
            workers=100,
            events=min(events, 3000),
            spool=False,
            max_queue=TARGET_MAX_QUEUE,
            warmup=TARGET_WARMUP,
            flush_timeout=2.0,
        )
        for _ in range(3)
    ]
    slow_backpressure = _run(
        mode="slow",
        delay=0.05,
        workers=100,
        events=min(events, 3000),
        spool=False,
        max_queue=1000,
    )
    high_rate_runs = [
        _run(
            mode="fast",
            delay=0.0,
            workers=100,
            events=min(events, HIGH_RATE_EVENTS),
            spool=False,
            max_queue=TARGET_MAX_QUEUE,
            transport_workers=HIGH_RATE_TRANSPORT_WORKERS,
            warmup=TARGET_WARMUP,
            flush_timeout=2.0,
        )
        for _ in range(3)
    ]
    backpressure_p999 = slow_backpressure["p999_ms"]
    slow_fill = statistics.median(run["batch_fill_ratio"] for run in slow_runs)
    slow_limit = _slow_p999_limit(dead["p999_ms"])
    checks.append(
        _check(
            "slow_sink_p999",
            backpressure_p999 < slow_limit,
            f"backpressure p99.9={backpressure_p999} ms (limit {slow_limit:.3f})",
        )
    )
    checks.append(
        _check(
            "slow_sink_batch_fill",
            slow_fill >= 0.95,
            f"median fill={slow_fill} (minimum 0.95)",
        )
    )
    for run in slow_runs:
        checks.append(
            _check(
                "slow_sink_accounting",
                run["balanced"] and run["unaccounted"] == 0,
                f"balanced={run['balanced']} unaccounted={run['unaccounted']}",
            )
        )
    checks.append(
        _check(
            "slow_backpressure_accounting",
            slow_backpressure["balanced"] and slow_backpressure["unaccounted"] == 0,
            f"balanced={slow_backpressure['balanced']} "
            f"unaccounted={slow_backpressure['unaccounted']}",
        )
    )
    checks.extend(_target_checks(dead, slow_runs))
    high_rate = statistics.median(run["events_per_request"] for run in high_rate_runs)
    high_rate_lossless = all(run["zero_loss"] for run in high_rate_runs)
    high_rate_redaction = all(run["redaction_enabled"] for run in high_rate_runs)
    high_rate_p50 = statistics.median(run["p50_ms"] for run in high_rate_runs)
    checks.extend(
        [
            _check(
                "high_rate_events_per_request",
                high_rate >= TARGET_EVENTS_PER_REQUEST,
                f"median={high_rate} events/request (minimum {TARGET_EVENTS_PER_REQUEST})",
            ),
            _check(
                "high_rate_zero_loss",
                high_rate_lossless,
                f"zero_loss={high_rate_lossless} (rejected counts as loss)",
            ),
            _check(
                "high_rate_redaction",
                high_rate_redaction,
                f"redaction_enabled={high_rate_redaction}",
            ),
            _check(
                "high_rate_p50",
                high_rate_p50 < TARGET_P50_MS,
                f"median p50={high_rate_p50} ms (limit {TARGET_P50_MS})",
            ),
        ]
    )

    rejecting = _run(
        mode="reject",
        delay=0.0,
        workers=100,
        events=min(events, 3000),
        spool=False,
        max_queue=1000,
    )
    checks.append(
        _check(
            "rejecting_sink_p999",
            rejecting["p999_ms"] < 0.25,
            f"p99.9={rejecting['p999_ms']} ms (limit 0.25)",
        )
    )
    checks.append(
        _check(
            "rejecting_sink_accounting",
            rejecting["balanced"] and rejecting["unaccounted"] == 0,
            f"balanced={rejecting['balanced']} unaccounted={rejecting['unaccounted']}",
        )
    )
    checks.append(
        _check(
            "dead_sink_accounting",
            dead["balanced"] and dead["unaccounted"] == 0,
            f"balanced={dead['balanced']} unaccounted={dead['unaccounted']}",
        )
    )
    return checks


def _latest_soak_result() -> Path | None:
    evidence = ROOT / "docs" / "workbook" / "EVIDENCE" / "soak"
    candidates = sorted(evidence.glob("*/result.json"))
    if candidates:
        return candidates[-1]
    summary = sorted((ROOT / "docs" / "benchmarks").glob("soak-*.json"))
    return summary[-1] if summary else None


def _soak_checks(path: Path) -> list[dict[str, Any]]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [_check("soak_readable", False, f"{path}: {exc}")]
    samples = result.get("samples") or []
    balanced = bool(result.get("samples_balanced", True)) and all(
        sample.get("balanced") is True for sample in samples
    )
    return [
        _check(
            "soak_passed",
            result.get("passed") is True,
            f"{path} passed={result.get('passed')}",
        ),
        _check(
            "soak_sdk_growth",
            float(result.get("sdk_growth_mb", 1e9)) <= float(result.get("max_sdk_growth_mb", 8.0)),
            f"{result.get('sdk_growth_mb')} MiB (limit {result.get('max_sdk_growth_mb', 8.0)})",
        ),
        _check(
            "soak_sdk_slope",
            float(result.get("sdk_slope_mb_per_hour", 1e9))
            <= float(result.get("sdk_slope_limit", 1.0)),
            f"{result.get('sdk_slope_mb_per_hour')} MiB/h "
            f"(limit {result.get('sdk_slope_limit', 1.0)})",
        ),
        _check(
            "soak_rss_growth",
            float(result.get("rss_growth_mb", 1e9)) <= float(result.get("max_growth_mb", 16.0)),
            f"{result.get('rss_growth_mb')} MiB (limit {result.get('max_growth_mb', 16.0)})",
        ),
        _check(
            "soak_rss_slope",
            float(result.get("rss_slope_mb_per_hour", 1e9))
            <= float(result.get("rss_slope_limit", 10.0)),
            f"{result.get('rss_slope_mb_per_hour')} MiB/h "
            f"(limit {result.get('rss_slope_limit', 10.0)})",
        ),
        _check(
            "soak_threads",
            int(result.get("peak_threads", 10**9)) <= int(result.get("max_threads", 16)),
            f"peak={result.get('peak_threads')} (limit {result.get('max_threads', 16)})",
        ),
        _check("soak_accounting", balanced and not result.get("error"), f"balanced={balanced}"),
    ]


def _pytest_gate(name: str, targets: list[str]) -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "packages") + os.pathsep + env.get("PYTHONPATH", "")
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rf", "--tb=short", *targets],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = (process.stdout + process.stderr).strip()
    lines = output.splitlines()
    if process.returncode == 0:
        detail = lines[-1] if lines else "no output"
    else:
        detail = " | ".join(lines[-12:]) or "no output"
    return _check(name, process.returncode == 0, detail)


def _doctor_gate() -> dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "packages") + os.pathsep + env.get("PYTHONPATH", "")
    env["STRELTON_DSN"] = "not-a-dsn"
    process = subprocess.run(
        [sys.executable, "-m", "strelton.cli", "doctor"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    stderr = process.stderr
    actionable = "next:" in stderr and "Traceback" not in stderr
    return _check(
        "doctor_actionable",
        process.returncode == 2 and actionable,
        f"exit={process.returncode} actionable={actionable}",
    )


def run(*, events: int = 5000, soak_result: Path | None = None) -> dict[str, Any]:
    checks = _benchmark_gates(events)
    soak = soak_result or _latest_soak_result()
    if soak is None:
        checks.append(_check("soak_present", False, "no six-hour soak result found"))
    else:
        checks.extend(_soak_checks(soak))
    checks.append(
        _pytest_gate(
            "privacy_leakage",
            ["tests/test_privacy_hardening.py", "tests/test_redaction_corpus.py"],
        )
    )
    checks.append(_pytest_gate("crash_restart", ["tests/test_crash_recovery.py"]))
    checks.append(_pytest_gate("transport_faults", ["tests/test_production_transport.py"]))
    checks.append(_doctor_gate())
    return {
        "ok": all(check["ok"] for check in checks),
        "checks": checks,
        "soak_result": str(soak) if soak else "",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=5000)
    parser.add_argument("--soak-result", type=Path, default=None)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)
    result = run(events=args.events, soak_result=args.soak_result)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for check in result["checks"]:
        print(f"{'PASS' if check['ok'] else 'FAIL'} {check['name']}: {check['detail']}")
    print("release gate:", "PASS" if result["ok"] else "FAIL")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
