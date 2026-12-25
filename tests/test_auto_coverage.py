from __future__ import annotations

import pytest

from strelton.integrations.frameworks import SUPPORTED_FRAMEWORKS
from strelton.integrations.frameworks_auto import _INSTALLERS
from strelton.ops.verify import _AUTO_FRAMEWORKS


def test_every_supported_framework_has_an_auto_installer() -> None:
    assert set(SUPPORTED_FRAMEWORKS) <= set(_INSTALLERS)


def test_verify_knows_every_supported_framework() -> None:
    assert set(SUPPORTED_FRAMEWORKS) <= set(_AUTO_FRAMEWORKS)


def test_failing_installer_is_recorded_instead_of_vanishing() -> None:
    """A broken installer must be visible: hug and robyn both failed silently for a year (D109)."""
    from strelton.integrations import frameworks_auto, registry
    from strelton.ops.doctor import _integration_health

    def exploding_installer() -> None:
        raise RuntimeError("installer exploded")

    previous_state = registry._STATE.get("flask")
    previous_reason = registry._REASON.get("flask")
    original_installer = frameworks_auto._INSTALLERS["flask"]
    frameworks_auto._INSTALLERS["flask"] = exploding_installer
    try:
        frameworks_auto._on_import("flask")
        assert "flask" not in frameworks_auto._DONE, "a failed installer must stay retryable"
        failures = frameworks_auto.failed_installers()
        assert "installer exploded" in failures["flask"]

        status = registry.integration_status("flask")
        assert status["state"] == "FAILED"
        assert "installer exploded" in status["reason"]
        assert "flask" in _integration_health()["failed"]
    finally:
        with registry._STATE_LOCK:
            if previous_state is None:
                registry._STATE.pop("flask", None)
            else:
                registry._STATE["flask"] = previous_state
            if previous_reason is None:
                registry._REASON.pop("flask", None)
            else:
                registry._REASON["flask"] = previous_reason
        frameworks_auto._FAILED.pop("flask", None)
        frameworks_auto._DONE.discard("flask")
        frameworks_auto._INSTALLERS["flask"] = original_installer


def test_verify_reports_why_auto_instrumentation_failed(monkeypatch) -> None:
    pytest.importorskip("starlette")
    from strelton.integrations import registry
    from strelton.ops import verify

    previous_state = registry._STATE.get("starlette")
    previous_reason = registry._REASON.get("starlette")
    registry.mark_integration(
        "starlette", "FAILED", "ImportError: cannot import name 'Middleware'"
    )
    monkeypatch.setattr(verify, "_auto_patch_active", lambda name: False)
    try:
        stage = verify._framework_stage("starlette")
    finally:
        with registry._STATE_LOCK:
            if previous_state is None:
                registry._STATE.pop("starlette", None)
            else:
                registry._STATE["starlette"] = previous_state
            if previous_reason is None:
                registry._REASON.pop("starlette", None)
            else:
                registry._REASON["starlette"] = previous_reason
    assert stage["ok"] is False
    assert "cannot import name 'Middleware'" in stage["detail"]
