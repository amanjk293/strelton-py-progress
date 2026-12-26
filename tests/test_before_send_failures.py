from __future__ import annotations

import logging
from typing import Any

import pytest

import strelton

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


@pytest.fixture(autouse=True)
def _clean() -> Any:
    strelton.close(0.2)
    yield
    strelton.close(0.2)


def _capture(**options: Any) -> dict[str, Any]:
    seen: list[dict[str, Any]] = []
    before = dict(strelton.get_telemetry()["drops"])
    assert (
        strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=seen.append,
            integrations=[],
            default_integrations=False,
            **options,
        )
        is True
    )
    strelton.capture_message("one")
    strelton.capture_message("two")
    stats = strelton.stats()
    stats["seen"] = len(seen)
    after = dict(strelton.get_telemetry()["drops"])
    stats["drops"] = {
        reason: count - before.get(reason, 0)
        for reason, count in after.items()
        if count - before.get(reason, 0)
    }
    return stats


def _raises(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    raise RuntimeError("hook bug")


def _returns_text(event: dict[str, Any], hint: dict[str, Any]) -> Any:
    return "nope"


def _returns_none(event: dict[str, Any], hint: dict[str, Any]) -> None:
    return None


def _keeps(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    return event


def test_a_raising_before_send_warns_once_and_counts_the_drops(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="strelton"):
        stats = _capture(before_send=_raises)
    messages = [
        record.getMessage() for record in caplog.records if "before_send" in record.getMessage()
    ]
    assert len(messages) == 1
    assert "before_send raised RuntimeError: hook bug" in messages[0]
    assert stats["filtered"] == 2
    assert stats["delivered"] == 0
    assert stats["seen"] == 0
    assert stats["drops"] == {"before_send": 2}


def test_a_before_send_returning_a_non_dict_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="strelton"):
        stats = _capture(before_send=_returns_text)
    messages = [
        record.getMessage() for record in caplog.records if "before_send" in record.getMessage()
    ]
    assert len(messages) == 1
    assert "returned str, not a dict or None" in messages[0]
    assert stats["filtered"] == 2


def test_a_before_send_returning_none_stays_silent(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="strelton"):
        stats = _capture(before_send=_returns_none)
    assert [record for record in caplog.records if "before_send" in record.getMessage()] == []
    assert stats["filtered"] == 2
    assert stats["drops"] == {"before_send": 2}


def test_a_working_before_send_delivers_without_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="strelton"):
        stats = _capture(before_send=_keeps)
    assert [record for record in caplog.records if "before_send" in record.getMessage()] == []
    assert stats["delivered"] == 2
    assert stats["seen"] == 2


def test_a_raising_event_scrubber_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    def scrubber(event: dict[str, Any]) -> dict[str, Any]:
        raise ValueError("scrubber bug")

    with caplog.at_level(logging.WARNING, logger="strelton"):
        stats = _capture(event_scrubber=scrubber)
    messages = [
        record.getMessage() for record in caplog.records if "event_scrubber" in record.getMessage()
    ]
    assert len(messages) == 1
    assert "event_scrubber raised ValueError: scrubber bug" in messages[0]
    assert stats["filtered"] == 2
    assert stats["drops"] == {"event_scrubber": 2}
