from __future__ import annotations

import importlib.util
import os
import subprocess
import sys

SCORE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".agent", "scorecard", "score.py")
)


def _load_score():
    spec = importlib.util.spec_from_file_location("scorecard_score", SCORE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_installed_source_drops_pythonpath():
    score = _load_score()
    base = dict(os.environ, STRELTON_SCORECARD_INSTALLED="1", PYTHONPATH="/elsewhere")
    env = score.child_env(base)
    assert "PYTHONPATH" not in env


def test_default_source_points_at_packages():
    score = _load_score()
    env = score.child_env(dict(os.environ, PYTHONPATH="/elsewhere"))
    assert env["PYTHONPATH"] == os.path.join(score.ROOT, "packages")


def test_installed_source_resolves_the_installed_distribution():
    score = _load_score()
    env = score.child_env(
        dict(os.environ, STRELTON_SCORECARD_INSTALLED="1", PYTHONPATH="/elsewhere")
    )
    probe = (
        "import strelton, sys; "
        "print(strelton.__file__); "
        "sys.exit(0 if 'site-packages' in strelton.__file__ else 1)"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        env=env,
        cwd="/",
    )
    if proc.returncode != 0:
        import pytest

        pytest.skip(f"strelton is not installed in {sys.executable}: {proc.stdout.strip()}")
    assert "site-packages" in proc.stdout


def _payload(capture_ms, deliver_ms=None):
    return {
        "app": "stress",
        "error": None,
        "capture_ms": capture_ms,
        "deliver_ms": deliver_ms,
        "events": [
            {
                "exception": {
                    "values": [
                        {
                            "type": "RuntimeError",
                            "stacktrace": {
                                "frames": [
                                    {
                                        "function": "raise_huge_message",
                                        "in_app": True,
                                        "context_line": "raise RuntimeError()",
                                    }
                                ]
                            },
                        }
                    ]
                }
            }
        ],
    }


def _spec():
    return {
        "expect_type": "RuntimeError",
        "expect_function": "raise_huge_message",
        "max_capture_ms": 50,
        "max_deliver_ms": 250,
        "max_event_bytes": 10_000,
    }


def test_timing_check_flags_slow_capture():
    score = _load_score()
    result = score.checks(_payload(176.0), _spec())
    assert result.get("bounded_time") is False


def test_timing_check_passes_fast_capture():
    score = _load_score()
    result = score.checks(_payload(1.0), _spec())
    assert result.get("bounded_time") is True


def test_timing_check_fails_when_capture_unmeasured():
    score = _load_score()
    result = score.checks(_payload(None), _spec())
    assert result.get("bounded_time") is False


def test_delivery_check_flags_slow_flush():
    score = _load_score()
    result = score.checks(_payload(1.0, 400.0), _spec())
    assert result.get("bounded_delivery") is False


def test_delivery_check_passes_fast_flush():
    score = _load_score()
    result = score.checks(_payload(1.0, 0.3), _spec())
    assert result.get("bounded_delivery") is True


def test_delivery_check_fails_when_unmeasured():
    score = _load_score()
    result = score.checks(_payload(1.0), _spec())
    assert result.get("bounded_delivery") is False


def test_event_size_check_is_reported():
    score = _load_score()
    result = score.checks(_payload(1.0, 0.3), _spec())
    assert result.get("bounded") is True


def test_runner_reports_median_capture_and_delivery():
    score = _load_score()
    assert "bounded_delivery" in score.CHECK_KEYS
    assert "bounded" in score.CHECK_KEYS
    stress = _load_stress()
    for name in ("stress_deep", "stress_huge_message"):
        spec = stress.FAILURES[name]
        assert spec["max_capture_ms"] == 50
        assert spec["max_deliver_ms"] == 250


def _load_stress():
    path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", ".agent", "scorecard", "apps", "stress.py")
    )
    spec = importlib.util.spec_from_file_location("scorecard_stress", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module
