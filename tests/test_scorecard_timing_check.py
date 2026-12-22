from __future__ import annotations

import importlib.util
import os

SCORE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".agent", "scorecard", "score.py")
)


def _load_score():
    spec = importlib.util.spec_from_file_location("scorecard_score", SCORE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _payload(capture_ms):
    return {
        "app": "stress",
        "error": None,
        "capture_ms": capture_ms,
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
