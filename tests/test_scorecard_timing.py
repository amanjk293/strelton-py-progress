from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCORECARD = REPO / ".agent" / "scorecard"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def score():
    return load("scorecard_score", SCORECARD / "score.py")


@pytest.fixture(scope="module")
def cases(score):
    return score.cases()


def budgeted(cases, key):
    return [(app, name, spec) for app, name, spec in cases if spec.get(key)]


def payload(spec, capture_ms=1.0, deliver_ms=1.0):
    return {
        "sdk": "strelton",
        "app": "stress",
        "failure": "stress_deep",
        "events": [
            {
                "level": "error",
                "exception": {
                    "values": [
                        {
                            "type": spec["expect_type"],
                            "stacktrace": {
                                "frames": [
                                    {
                                        "function": spec["expect_function"],
                                        "in_app": True,
                                        "context_line": "raise RuntimeError('x')",
                                    }
                                ]
                            },
                        }
                    ]
                },
            }
        ],
        "error": None,
        "overhead_us": 1.0,
        "peak_bytes": 1,
        "capture_ms": capture_ms,
        "deliver_ms": deliver_ms,
    }


def test_every_declared_budget_is_actually_evaluated(score, cases):
    assert budgeted(cases, "max_capture_ms"), "no case declares max_capture_ms"
    assert budgeted(cases, "max_deliver_ms"), "no case declares max_deliver_ms"
    assert {"bounded_time", "bounded_delivery"} <= set(score.CHECK_KEYS)
    for app, name, spec in cases:
        result = score.checks(payload(spec), spec)
        if spec.get("max_capture_ms"):
            assert result.get("bounded_time") is True, f"{app}/{name} ignored max_capture_ms"
        if spec.get("max_deliver_ms"):
            assert result.get("bounded_delivery") is True, f"{app}/{name} ignored max_deliver_ms"


def test_a_slow_capture_fails_the_case(score, cases):
    _, _, spec = budgeted(cases, "max_capture_ms")[0]
    slow = payload(spec, capture_ms=spec["max_capture_ms"] * 4)
    assert score.checks(slow, spec)["bounded_time"] is False


def test_a_slow_delivery_fails_the_case(score, cases):
    _, _, spec = budgeted(cases, "max_deliver_ms")[0]
    slow = payload(spec, deliver_ms=spec["max_deliver_ms"] * 4)
    assert score.checks(slow, spec)["bounded_delivery"] is False


def test_an_unmeasured_budget_fails_the_case(score, cases):
    _, _, spec = budgeted(cases, "max_capture_ms")[0]
    unmeasured = payload(spec, capture_ms=None)
    assert score.checks(unmeasured, spec)["bounded_time"] is False
    _, _, spec = budgeted(cases, "max_deliver_ms")[0]
    unmeasured = payload(spec, deliver_ms=None)
    assert score.checks(unmeasured, spec)["bounded_delivery"] is False


def test_real_huge_capture_and_flush_finish_quickly():
    import strelton

    events: list = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        environment="scorecard",
        release="1.0.0",
        tracing=False,
    )
    try:
        started = time.perf_counter()
        try:
            raise RuntimeError("huge " + "x" * 5_000_000)
        except RuntimeError as exc:
            strelton.capture_exception(exc)
        strelton.close(5.0)
        total_ms = (time.perf_counter() - started) * 1000.0
    finally:
        strelton.close(5.0)

    assert events, "no event reached the handler"
    assert total_ms < 2000.0, f"capture plus flush took {total_ms:.1f} ms"
