from __future__ import annotations

from tools.soak_process import _slope_mb_per_hour, run


def test_process_soak_uses_separate_sink_and_reports_memory() -> None:
    result = run(seconds=0.5, interval=0.005, max_growth_mb=64.0, max_threads=16)
    assert result["passed"], result
    assert result["separate_sink"] is True
    assert result["sink_requests"] > 0
    assert result["rss_growth_mb"] <= 64.0
    assert "uss_growth_mb" in result


def test_soak_slope_is_mb_per_hour() -> None:
    assert _slope_mb_per_hour([(0.0, 10.0), (1.0, 12.0)]) == 2.0
    assert _slope_mb_per_hour([(0.0, 10.0)]) == 0.0
