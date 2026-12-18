from __future__ import annotations

from tools.blind_debug import run


def test_recommended_profile_covers_all_diagnostic_scenarios() -> None:
    result = run("recommended")
    assert result["passed"] == result["total"], result
    assert result["score"] == 1.0


def test_strict_profile_remains_privacy_first() -> None:
    result = run("strict")
    assert result["passed"] < result["total"]
    assert not any(row["has_source"] for row in result["scenarios"])
    assert not any(row["has_locals"] for row in result["scenarios"])
