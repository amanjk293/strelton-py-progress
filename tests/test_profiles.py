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


def test_doctor_invalid_dsn_returns_structured_error():
    report = run_doctor(env={"STRELTON_DSN": "not-a-dsn"})
    assert report["ok"] is False
    assert report["checks"]["config_error"] == "ConnectionConfigError"
    assert report["checks"]["config_error_detail"] == "unsupported scheme ''"
    assert "no DSN configured" not in report["issues"]
    assert any(
        issue == "config error: ConnectionConfigError: unsupported scheme ''"
        for issue in report["issues"]
    )


def test_strict_init_rejects_bad_key_instead_of_silent_disable():
    with pytest.raises(Exception, match="key must start"):
        strelton.init(dsn="https://bad@localhost/1", strict=True)


def test_doctor_cli_reports_config_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path,
) -> None:
    from strelton.cli import main

    monkeypatch.setenv("STRELTON_DSN", "not-a-dsn")
    monkeypatch.setenv("STRELTON_CONFIG_DIR", str(tmp_path))
    assert main(["doctor"]) == 2
    captured = capsys.readouterr()
    assert "configuration error: ConnectionConfigError: unsupported scheme" in captured.err
    assert "no DSN configured" not in captured.err
    assert "Traceback" not in captured.err


def test_doctor_cli_verbose_returns_full_report(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path,
) -> None:
    from strelton.cli import main

    monkeypatch.setenv("STRELTON_DSN", "not-a-dsn")
    monkeypatch.setenv("STRELTON_CONFIG_DIR", str(tmp_path))
    assert main(["doctor", "--verbose"]) == 1
    captured = capsys.readouterr()
    assert "config_error" in captured.out


def test_latency_profile_tunes_adaptive_transport():
    import strelton._facade as facade

    strelton.init(dsn=DSN, dry_run=True, profile="latency", strict=True)
    try:
        config = facade._state.transport._config
        assert config.adaptive_hysteresis == 1
        assert config.batch_window == 0.001
        assert strelton.get_init_diagnostics()["profile"] == "latency"
    finally:
        strelton.close(0.1)


def test_throughput_profile_keeps_batch_mode():
    import strelton._facade as facade

    strelton.init(dsn=DSN, dry_run=True, profile="throughput", strict=True)
    try:
        config = facade._state.transport._config
        assert config.adaptive_batching is False
        assert strelton.get_init_diagnostics()["profile"] == "throughput"
    finally:
        strelton.close(0.1)


def _transport_config(profile: str | None, **options) -> object:
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=lambda event: None,
        profile=profile,
        integrations=[],
        default_integrations=False,
        **options,
    )
    try:
        return strelton._facade._state.transport._config
    finally:
        strelton.close(0.1)


def test_throughput_profile_uses_larger_batches_and_no_adaptive_batching():
    default = _transport_config(None)
    throughput = _transport_config("throughput")
    assert throughput.adaptive_batching is False
    assert throughput.batch_size > default.batch_size


def test_throughput_profile_keeps_an_explicit_batch_size():
    config = _transport_config("throughput", batch_size=16)
    assert config.batch_size == 16


def test_latency_profile_uses_a_one_millisecond_window():
    assert _transport_config("latency").batch_window == pytest.approx(0.001)
