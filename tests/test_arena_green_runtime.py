from __future__ import annotations

from typing import Any

from benchmarks.arena import run as arena_run


def _green() -> dict[str, dict[str, Any]]:
    return {
        "strelton": {
            "thread": {
                "p50_ms": 0.176,
                "p99_ms": 0.412,
                "worst_gap_ms": 43.8,
                "median_gap_ms": 5.1,
                "gap_samples": 196,
                "iterations": 40,
                "samples": 2,
            },
            "inline": {
                "p50_ms": 404.025,
                "p99_ms": 433.1,
                "worst_gap_ms": 2458.0,
                "median_gap_ms": 5.1,
                "gap_samples": 19,
                "iterations": 6,
                "samples": 2,
            },
        }
    }


def _report(green: dict[str, dict[str, Any]] | None) -> str:
    return arena_run.report([], {}, {}, {}, green=green)


def test_report_renders_the_green_runtime_section() -> None:
    text = _report(_green())
    assert "## E2. green runtime (eventlet threads-only patch, 400 ms collector)" in text
    assert "| strelton | thread | 0.176 | 43.8 | 5.1 | 40 | 2 |  |" in text
    assert "| strelton | inline | 404.025 | 2458.0 | 5.1 | 6 | 2 |  |" in text


def test_report_marks_a_failed_green_run_instead_of_hiding_it() -> None:
    text = _report({"strelton": {"thread": {"error": "ModuleNotFoundError: eventlet"}}})
    expected = "| strelton | thread | n/a | n/a | n/a | n/a | 0 | ModuleNotFoundError: eventlet |"
    assert expected in text


def test_report_omits_the_section_without_green_data() -> None:
    assert "## E2." not in _report(None)
    assert "## E2." not in _report({})


def test_run_green_only_covers_strelton() -> None:
    assert arena_run.run_green("sentry", {}) == {}
    assert arena_run.run_green("otel", {}) == {}
