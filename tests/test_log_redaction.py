from __future__ import annotations

import strelton
from strelton.observability.logs import redact_log_text


def test_redact_log_text_masks_common_pii():
    text = redact_log_text(
        "user alice@example.com token=abcdef123 card 4111 1111 1111 1111"
    )
    assert "alice@example.com" not in text
    assert "abcdef123" not in text
    assert "4111" not in text


def test_capture_log_redacts_message_and_attributes():
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        strelton.capture_log(
            "login failed for alice@example.com password=hunter2",
            level="warning",
            attributes={"user_id": "alice@example.com", "service": "api"},
        )
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    log = next(event for event in events if event.get("event_type") == "log")
    assert "alice@example.com" not in log["message"]
    assert "hunter2" not in log["message"]
    assert log["attributes"]["user_id"] == "<email>"
    assert log["attributes"]["service"] == "api"
