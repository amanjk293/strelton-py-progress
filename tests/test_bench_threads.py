from __future__ import annotations

from tools.bench_threads import bench


def test_thread_benchmark_runs():
    result = bench(200, 4)
    assert result["events"] == 200 and result["p99_ms"] >= 0
