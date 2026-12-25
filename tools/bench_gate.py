#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT / "packages", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

DEFAULT_BASELINE = ROOT / "docs" / "benchmarks" / "baseline.json"
DEFAULT_HISTORY = ROOT / "docs" / "benchmarks" / "history.jsonl"
DEFAULT_LATEST = ROOT / "docs" / "benchmarks" / "latest.json"
DEFAULT_MARKDOWN = ROOT / "docs" / "benchmarks.md"


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def capture_latency(events: int) -> dict[str, float]:
    import strelton

    samples: list[float] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=lambda event: None,
    )
    try:
        cold_started = time.perf_counter_ns()
        strelton.capture_exception(ValueError("benchmark cold"))
        cold_ms = (time.perf_counter_ns() - cold_started) / 1_000_000.0
        for index in range(events):
            started = time.perf_counter_ns()
            strelton.capture_exception(ValueError(f"benchmark {index}"))
            samples.append((time.perf_counter_ns() - started) / 1_000_000.0)
        strelton.flush(5.0)
    finally:
        strelton.close(0.5)
    return {
        "capture_cold_ms": round(cold_ms, 4),
        "capture_p50_ms": round(_percentile(samples, 0.50), 4),
        "capture_p95_ms": round(_percentile(samples, 0.95), 4),
        "capture_p99_ms": round(_percentile(samples, 0.99), 4),
        "capture_p99_9_ms": round(_percentile(samples, 0.999), 4),
        "capture_mean_ms": round(statistics.fmean(samples), 4) if samples else 0.0,
    }


def payload_bytes() -> int:
    import strelton

    events: list[dict[str, Any]] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        strelton.capture_exception(ValueError("benchmark payload"))
        strelton.flush(5.0)
    finally:
        strelton.close(0.5)
    assert events, "capture produced no event"
    return len(json.dumps(events[0], separators=(",", ":")).encode("utf-8"))


def cold_start(runs: int) -> dict[str, float]:
    import bench_coldstart

    result = bench_coldstart.bench(runs=runs)
    return {
        "import_p50_ms": float(result["import_ms"]["p50"]),
        "import_p99_ms": float(result["import_ms"]["p99"]),
        "init_p50_ms": float(result["init_ms"]["p50"]),
        "init_p99_ms": float(result["init_ms"]["p99"]),
    }


def sink_throughput(events: int, workers: int) -> dict[str, float]:
    import benchmark

    result = benchmark.latency_run(
        sdk="strelton",
        workers=workers,
        events=events,
        payload=0,
        kind="message",
        think_ms=0.0,
        warmup=min(100, events),
        network=True,
        dedupe_window=0.0,
        max_queue=max(events, 10_000),
        attach_stacktrace=False,
    )
    return {
        "throughput_per_s": float(result.throughput),
        "sink_p99_ms": float(result.p99_ms),
        "sink_p99_9_ms": float(result.p999_ms),
        "sink_sent": float(result.sent),
        "sink_dropped": float(result.dropped),
    }


def memory_growth(events: int) -> dict[str, float]:
    import benchmark

    result = benchmark.memory_run(
        sdk="strelton",
        workers=1,
        events=events,
        payload=0,
        kind="message",
        network=True,
        dedupe_window=0.0,
        max_queue=max(events, 10_000),
        trace=False,
        attach_stacktrace=False,
    )
    return {
        "rss_growth_mb": float(result.rss_growth_mb),
        "rss_peak_mb": float(result.rss_peak_mb),
    }


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def measure(*, events: int, cold_runs: int, workers: int) -> dict[str, float]:
    metrics: dict[str, float] = {}
    metrics.update(capture_latency(events))
    metrics["exception_bytes"] = float(payload_bytes())
    metrics.update(cold_start(cold_runs))
    metrics.update(sink_throughput(events, workers))
    metrics.update(memory_growth(events))
    return metrics


def load_baseline(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def check(metrics: dict[str, float], baseline: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    for name, limits in baseline.get("metrics", {}).items():
        value = metrics.get(name)
        if value is None:
            failures.append(f"{name}: missing")
            continue
        maximum = limits.get("max")
        minimum = limits.get("min")
        if maximum is not None and value > float(maximum):
            failures.append(f"{name}: {value:.4f} > {maximum}")
        if minimum is not None and value < float(minimum):
            failures.append(f"{name}: {value:.4f} < {minimum}")
    return failures


def append_history(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def read_history(path: Path, limit: int = 50) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries[-limit:]


def render_markdown(history: list[dict[str, Any]], path: Path) -> None:
    lines = [
        "# Performance history",
        "",
        "Generated by `tools/bench_gate.py` in CI. Every row is a real run of",
        "the capture path, cold start, local sink and memory benchmark. The",
        "thresholds live in `docs/benchmarks/baseline.json`.",
        "",
        "## Release-to-release comparisons",
        "",
        "- [1.6.0 / 1.6.1 / 1.6.3 controlled comparison]"
        "(benchmarks/release-compare-1.6.0-1.6.3.md)",
        "- [1.6.3 / 1.6.4 controlled comparison]"
        "(benchmarks/release-compare-1.6.3-1.6.4.md)",
        "",
        "| When | Commit | Python | Capture p50 | Capture p99 | Capture p99.9 | "
        "Import p99 | Init p99 | Exception bytes | Throughput | RSS growth | "
        "Result |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for entry in history:
        metrics = entry.get("metrics", {})
        lines.append(
            "| {when} | `{commit}` | {python} | {p50:.3f} ms | {p99:.3f} ms | "
            "{p999:.3f} ms | {import_p99:.1f} ms | {init_p99:.1f} ms | "
            "{bytes_} B | {throughput:.0f}/s | {rss:.1f} MB | {result} |".format(
                when=str(entry.get("when", ""))[:19],
                commit=str(entry.get("commit", ""))[:12],
                python=entry.get("python", ""),
                p50=float(metrics.get("capture_p50_ms", 0.0)),
                p99=float(metrics.get("capture_p99_ms", 0.0)),
                p999=float(metrics.get("capture_p99_9_ms", 0.0)),
                import_p99=float(metrics.get("import_p99_ms", 0.0)),
                init_p99=float(metrics.get("init_p99_ms", 0.0)),
                bytes_=int(metrics.get("exception_bytes", 0)),
                throughput=float(metrics.get("throughput_per_s", 0.0)),
                rss=float(metrics.get("rss_growth_mb", 0.0)),
                result="PASS" if entry.get("ok") else "FAIL",
            )
        )
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-bench-gate")
    parser.add_argument("--events", type=int, default=2_000)
    parser.add_argument("--cold-runs", type=int, default=5)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    parser.add_argument("--history", default=str(DEFAULT_HISTORY))
    parser.add_argument("--latest", default=str(DEFAULT_LATEST))
    parser.add_argument("--markdown", default=str(DEFAULT_MARKDOWN))
    parser.add_argument("--no-history", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)
    baseline_path = Path(args.baseline)
    history_path = Path(args.history)
    latest_path = Path(args.latest)
    markdown_path = Path(args.markdown)
    baseline = load_baseline(baseline_path)
    metrics = measure(
        events=args.events,
        cold_runs=args.cold_runs,
        workers=args.workers,
    )
    failures = check(metrics, baseline)
    entry = {
        "schema": "strelton-benchmark-history/1",
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": _git_commit(),
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "system": platform.system(),
        "machine": platform.machine(),
        "metrics": metrics,
        "failures": failures,
        "ok": not failures,
    }
    if not args.no_history:
        append_history(history_path, entry)
        history = read_history(history_path)
    else:
        history = [*read_history(history_path), entry]
    latest_path.parent.mkdir(parents=True, exist_ok=True)
    latest_path.write_text(
        json.dumps(entry, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    render_markdown(history, markdown_path)
    if args.json_out:
        output = Path(args.json_out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(entry, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(entry, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
