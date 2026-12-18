from __future__ import annotations

from tools.soak_process import run


def test_process_soak_uses_separate_sink_and_reports_memory() -> None:
    result = run(seconds=0.5, interval=0.005, max_growth_mb=64.0, max_threads=16)
    assert result["passed"], result
    assert result["separate_sink"] is True
    assert result["sink_requests"] > 0
    assert result["rss_growth_mb"] <= 64.0
    assert "uss_growth_mb" in result
