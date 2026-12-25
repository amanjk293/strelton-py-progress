from __future__ import annotations

import json
from pathlib import Path

from tools import bench_gate

ROOT = Path(__file__).resolve().parents[1]


def test_baseline_check_rejects_regressions_and_missing_metrics() -> None:
    baseline = bench_gate.load_baseline(
        ROOT / "docs" / "benchmarks" / "baseline.json"
    )
    metrics = {
        "capture_p50_ms": 0.1,
        "capture_p95_ms": 0.2,
        "capture_p99_ms": 0.3,
        "capture_p99_9_ms": 0.4,
        "capture_mean_ms": 0.1,
        "capture_cold_ms": 8.0,
        "exception_bytes": 1000,
        "import_p50_ms": 10.0,
        "import_p99_ms": 12.0,
        "init_p50_ms": 100.0,
        "init_p99_ms": 120.0,
        "throughput_per_s": 5000.0,
        "sink_p99_ms": 2.0,
        "sink_dropped": 0.0,
        "rss_growth_mb": 1.0,
        "rss_peak_mb": 40.0,
    }
    assert bench_gate.check(metrics, baseline) == []
    regressed = dict(metrics, capture_p99_ms=99.0)
    failures = bench_gate.check(regressed, baseline)
    assert failures == ["capture_p99_ms: 99.0000 > 5.0"]
    assert "throughput_per_s: missing" in bench_gate.check(
        {key: value for key, value in metrics.items() if key != "throughput_per_s"},
        baseline,
    )


def test_history_and_markdown_are_reproducible(tmp_path: Path) -> None:
    history = tmp_path / "history.jsonl"
    entry = {
        "schema": "strelton-benchmark-history/1",
        "when": "2026-12-16T00:00:00Z",
        "commit": "abcdef123456",
        "python": "3.13.15",
        "metrics": {
            "capture_p50_ms": 0.1,
            "capture_p99_ms": 0.2,
            "import_p99_ms": 10.0,
            "init_p99_ms": 100.0,
            "exception_bytes": 1000,
            "throughput_per_s": 5000.0,
            "rss_growth_mb": 1.0,
        },
        "ok": True,
    }
    bench_gate.append_history(history, entry)
    assert bench_gate.read_history(history) == [entry]
    markdown = tmp_path / "benchmarks.md"
    bench_gate.render_markdown([entry], markdown)
    text = markdown.read_text(encoding="utf-8")
    assert "| 2026-12-16T00:00:00 | `abcdef123456` |" in text
    assert "PASS" in text


def test_bench_gate_runs_with_temporary_history(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps(
            {
                "metrics": {
                    "capture_p50_ms": {"max": 10.0},
                    "capture_p95_ms": {"max": 10.0},
                    "capture_p99_ms": {"max": 10.0},
                    "capture_mean_ms": {"max": 10.0},
                    "exception_bytes": {"max": 10000},
                    "import_p50_ms": {"max": 1000.0},
                    "import_p99_ms": {"max": 1000.0},
                    "init_p50_ms": {"max": 1000.0},
                    "init_p99_ms": {"max": 1000.0},
                    "throughput_per_s": {"min": 1.0},
                    "sink_p99_ms": {"max": 1000.0},
                    "sink_dropped": {"max": 100.0},
                    "rss_growth_mb": {"max": 1024.0},
                    "rss_peak_mb": {"max": 4096.0},
                }
            }
        ),
        encoding="utf-8",
    )
    assert (
        bench_gate.main(
            [
                "--events",
                "50",
                "--cold-runs",
                "1",
                "--workers",
                "1",
                "--baseline",
                str(baseline),
                "--history",
                str(tmp_path / "history.jsonl"),
                "--latest",
                str(tmp_path / "latest.json"),
                "--markdown",
                str(tmp_path / "benchmarks.md"),
                "--json-out",
                str(tmp_path / "out.json"),
            ]
        )
        == 0
    )
    assert (tmp_path / "history.jsonl").exists()
    assert json.loads((tmp_path / "out.json").read_text())["ok"] is True


def test_capture_latency_records_the_cold_sample_separately() -> None:
    metrics = bench_gate.capture_latency(5)
    assert metrics["capture_cold_ms"] > 0
    assert metrics["capture_p99_ms"] > 0
