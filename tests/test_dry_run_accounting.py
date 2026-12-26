from __future__ import annotations

import logging
from typing import Any

import pytest

import strelton

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


@pytest.fixture(autouse=True)
def _clean() -> Any:
    strelton.close(0.5)
    yield
    strelton.close(0.5)


def _init(**overrides: Any) -> None:
    options: dict[str, Any] = {
        "dsn": DSN,
        "dry_run": True,
        "handler": lambda event: None,
        "integrations": [],
        "default_integrations": False,
    }
    options.update(overrides)
    assert strelton.init(**options) is True


def test_a_working_handler_sees_every_event() -> None:
    seen: list[dict[str, Any]] = []
    _init(handler=seen.append)
    for index in range(3):
        strelton.capture_message(f"ok {index}")
    stats = strelton.stats()
    assert [event["message"] for event in seen] == ["ok 0", "ok 1", "ok 2"]
    assert stats["delivered"] == 3
    assert stats["filtered"] == 0
    assert stats["balanced"] is True


def test_a_raising_handler_drops_the_event_and_warns_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[dict[str, Any]] = []

    def handler(event: dict[str, Any]) -> None:
        seen.append(event)
        raise RuntimeError("sink down")

    _init(handler=handler)
    with caplog.at_level(logging.WARNING, logger="strelton"):
        for index in range(3):
            strelton.capture_message(f"boom {index}")
    stats = strelton.stats()
    assert len(seen) == 3
    assert stats["delivered"] == 0
    assert stats["filtered"] == 3
    assert stats["generated"] == 3
    assert stats["balanced"] is True
    warnings = [record for record in caplog.records if "capture handler raised" in record.message]
    assert len(warnings) == 1
    assert "RuntimeError" in warnings[0].getMessage()
    assert "sink down" in warnings[0].getMessage()


def test_before_send_drops_are_counted_as_filtered_in_dry_run() -> None:
    seen: list[dict[str, Any]] = []
    _init(handler=seen.append, before_send=lambda event, hint: None)
    for index in range(2):
        strelton.capture_message(f"drop {index}")
    stats = strelton.stats()
    assert seen == []
    assert stats["delivered"] == 0
    assert stats["filtered"] == 2
    assert stats["generated"] == 2
    assert stats["balanced"] is True
