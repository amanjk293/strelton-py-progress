from __future__ import annotations

from strelton.metrics import timer


def test_timer_records_histogram_and_percentiles():
    elapsed = timer("request.duration")
    elapsed.record(0.01)
    elapsed.record(0.02)
    elapsed.record(0.03)
    elapsed.record(0.04)
    snapshot = elapsed.snapshot()
    assert snapshot["count"] == 4
    assert snapshot["unit"] == "ms"
    assert snapshot["p50"] is not None
    assert snapshot["p50"] <= snapshot["p90"] <= snapshot["p99"]
    assert 10 <= snapshot["p50"] <= 50
    assert snapshot["max"] == 40.0


def test_histogram_percentile_rejects_bad_quantile():
    elapsed = timer("x")
    try:
        elapsed.percentile(2)
    except ValueError as exc:
        assert "quantile" in str(exc)
    else:
        raise AssertionError("expected ValueError")
