from __future__ import annotations

import pytest

import strelton
from strelton.ops.doctor import run_doctor

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _capture(profile: str) -> dict:
    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        profile=profile,
        strict=True,
    )
    try:
        def boom():
            secret = "hunter2"
            if secret:
                raise RuntimeError("boom")

        try:
            boom()
        except Exception as exc:
            strelton.capture_exception(exc)
        strelton.flush(1.0)
        return events[0]
    finally:
        strelton.close(0.1)


def test_recommended_profile_captures_source_and_locals():
    event = _capture("recommended")
    frame = next(frame for frame in event["frames"] if frame["function"] == "boom")
    assert frame["context_line"].strip().startswith("raise RuntimeError")
    assert frame["locals"]["secret"] == "[Filtered]"


def test_strict_profile_does_not_capture_source_or_locals():
    event = _capture("strict")
    frame = next(frame for frame in event["frames"] if frame["function"] == "boom")
    assert "context_line" not in frame
    assert "locals" not in frame


def test_minimal_profile_disables_source_locals_and_breadcrumbs():
    event = _capture("minimal")
    frame = next(frame for frame in event["frames"] if frame["function"] == "boom")
    assert "context_line" not in frame
    assert "locals" not in frame
    diagnostics = strelton.get_init_diagnostics()
    assert diagnostics["profile"] == "minimal"


def test_invalid_profile_is_rejected():
    with pytest.raises(ValueError, match="profile must be"):
        strelton.init(dsn=DSN, dry_run=True, profile="paranoid")


def test_doctor_reports_profile():
    report = run_doctor(
        env={
            "STRELTON_DSN": DSN,
            "STRELTON_PROFILE": "recommended",
            "STRELTON_ALLOW_SOURCE_CONTEXT": "1",
            "STRELTON_ALLOW_LOCALS": "1",
        }
    )
    assert report["checks"]["profile"] == {
        "name": "recommended",
        "source_context": True,
        "locals": True,
    }
