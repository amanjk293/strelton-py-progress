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


def test_submodule_import_does_not_run_an_installer_early() -> None:
    from strelton.integrations import frameworks_auto

    calls: list[str] = []
    original_installer = frameworks_auto._INSTALLERS["bottle"]
    frameworks_auto._INSTALLERS["bottle"] = lambda: calls.append("bottle")
    frameworks_auto._DONE.discard("bottle")
    try:
        frameworks_auto._on_import("bottle.ext")
        assert calls == []
        assert "bottle" not in frameworks_auto._DONE
        frameworks_auto._on_import("bottle")
        assert calls == ["bottle"]
    finally:
        frameworks_auto._DONE.discard("bottle")
        frameworks_auto._INSTALLERS["bottle"] = original_installer


def test_success_after_a_failure_clears_the_failure_record() -> None:
    from strelton.integrations import frameworks_auto

    attempts: list[int] = []
    original_installer = frameworks_auto._INSTALLERS["bottle"]

    def flaky() -> None:
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("first attempt fails")

    frameworks_auto._INSTALLERS["bottle"] = flaky
    frameworks_auto._DONE.discard("bottle")
    frameworks_auto._FAILED.pop("bottle", None)
    try:
        frameworks_auto._on_import("bottle")
        assert "bottle" in frameworks_auto.failed_installers()
        frameworks_auto._on_import("bottle")
        assert "bottle" not in frameworks_auto.failed_installers()
        assert "bottle" in frameworks_auto._DONE
    finally:
        frameworks_auto._DONE.discard("bottle")
        frameworks_auto._FAILED.pop("bottle", None)
        frameworks_auto._INSTALLERS["bottle"] = original_installer
