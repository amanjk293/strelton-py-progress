from __future__ import annotations

import json

import strelton

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"
TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def _capture_with_locals() -> dict:
    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        profile="recommended",
        strict=True,
    )

    def boom() -> None:
        password = "hunter2"
        email = "alice@example.com"
        card = "4111 1111 1111 1111"  # noqa: F841
        token = TOKEN  # noqa: F841
        ip = "192.168.1.10"  # noqa: F841
        nested = {"password": "hunter2", "list": [email]}  # noqa: F841
        strelton.add_breadcrumb(message=f"login {email} {password}")
        raise RuntimeError(f"failed for {email} with {password}")

    try:
        boom()
    except Exception as exc:
        strelton.capture_exception(exc)
    strelton.flush(1.0)
    strelton.close(0.1)
    return events[0]


def test_recommended_locals_do_not_leak_secrets() -> None:
    event = _capture_with_locals()
    frame = next(frame for frame in event["frames"] if frame["function"] == "boom")
    local = frame["locals"]
    assert local["password"] == "[Filtered]"
    assert local["email"] == "[Filtered]"
    assert local["card"] == "[Filtered]"
    assert local["token"] == "[Filtered]"
    assert local["ip"] == "192.168.1.0"
    assert local["nested"]["password"] == "[Filtered]"
    assert local["nested"]["list"] == ["[Filtered]"]
    assert event["exception"]["values"][0]["value"] == "failed for [Filtered] with [Filtered]"
    payload = json.dumps(event)
    for secret in (
        "hunter2",
        "alice@example.com",
        "4111 1111 1111 1111",
        TOKEN,
        "192.168.1.10",
    ):
        assert secret not in payload


def test_top_level_secret_is_removed_from_free_text() -> None:
    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        profile="recommended",
        strict=True,
    )
    try:
        strelton.capture_event({"message": "token is hunter2", "token": "hunter2"})
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert events[0]["message"] == "token is [Filtered]"
    assert events[0]["token"] == "[Filtered]"
