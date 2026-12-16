from __future__ import annotations

import json

from tools import benchmark


def test_aggregate_reports_median_mean_ci_and_raw_repeats() -> None:
    raw = [
        {
            "sdk": "strelton",
            "kind": "message",
            "workers": 10,
            "payload": 0,
            "think_ms": 0.0,
            "network": False,
            "repeat": repeat,
            "throughput": value,
            "p99_ms": value * 2,
        }
        for repeat, value in enumerate([100.0, 110.0, 120.0, 130.0, 140.0])
    ]
    aggregates = benchmark._aggregate(raw)
    assert len(aggregates) == 1
    entry = aggregates[0]
    assert entry["runs"] == 5
    assert entry["repeats"] == [0, 1, 2, 3, 4]
    assert entry["throughput"]["median"] == 120.0
    assert entry["throughput"]["mean"] == 120.0
    assert entry["throughput"]["min"] == 100.0
    assert entry["throughput"]["max"] == 140.0
    assert entry["throughput"]["ci95"] > 0
    assert entry["p99_ms"]["median"] == 240.0


def test_benchmark_main_runs_isolated_repeats_and_preserves_raw_trials(tmp_path) -> None:
    output = tmp_path / "benchmark.json"
    assert (
        benchmark.main(
            [
                "--sdk",
                "strelton",
                "--workers",
                "1",
                "--events",
                "20",
                "--payload",
                "0",
                "--kind",
                "message",
                "--repeat",
                "2",
                "--warmup",
                "0",
                "--json-out",
                str(output),
            ]
        )
        == 0
    )
    report = json.loads(output.read_text())
    assert report["config"]["isolated_processes"] is True
    assert report["config"]["repeat"] == 2
    assert len(report["raw_trials"]) == 2
    assert len(report["aggregates"]) == 1
    assert report["aggregates"][0]["runs"] == 2
    assert {trial["repeat"] for trial in report["raw_trials"]} == {0, 1}
    for trial in report["raw_trials"]:
        assert trial["sdk"] == "strelton"
        assert trial["sent"] == 20
        assert trial["dropped"] == 0
        assert trial["cpu_time_s"] > 0
        assert trial["thread_count"] >= 1
