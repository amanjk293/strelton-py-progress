from __future__ import annotations

import strelton

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _capture(consent, event):
    events: list[dict] = []
    assert strelton.init(dsn=DSN, dry_run=True, handler=events.append)
    try:
        strelton.set_consent(consent)
        if event == "error":
            strelton.capture_exception(RuntimeError("boom"))
        else:
            strelton.capture_log("hello", level="info")
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
        strelton.set_consent(("all",))
    return events


def test_consent_gates_errors_and_logs():
    assert _capture((), "error") == []
    assert _capture(("errors",), "error")
    assert _capture((), "log") == []
    assert _capture(("logs",), "log")


def test_ip_redaction_modes():
    from strelton.core.config import Config

    full = Config.from_environment({"STRELTON_DSN": DSN, "STRELTON_REDACTION_IP": "keep"})
    hashed = Config.from_environment({"STRELTON_DSN": DSN, "STRELTON_REDACTION_IP": "hash"})
    truncated = Config.from_environment(
        {"STRELTON_DSN": DSN, "STRELTON_REDACTION_IP": "truncate"}
    )
    assert full.redaction_ip == "keep"
    assert hashed.redaction_ip == "hash"
    assert truncated.redaction_ip == "truncate"
