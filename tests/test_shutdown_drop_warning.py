from __future__ import annotations

import logging
import tempfile
from typing import Any

import pytest

from strelton.observability.transport import Transport, TransportConfig

DEAD = "http://127.0.0.1:9/1"


def _transport(**options: Any) -> Transport:
    return Transport(
        TransportConfig(
            endpoint=DEAD,
            mode="at_exit",
            batch_size=1,
            timeout=0.2,
            max_retries=0,
            client_reports=False,
            **options,
        )
    )


def _messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if "could not be delivered before shutdown" in record.getMessage()
    ]


def test_a_shutdown_drop_without_a_spool_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    transport = _transport()
    for index in range(2):
        transport.send({"event_id": f"e{index}"})
    with caplog.at_level(logging.WARNING, logger="strelton"):
        report = transport.close(1.0)
    messages = _messages(caplog)
    assert len(messages) == 1
    assert messages[0].startswith("strelton: 2 event(s)")
    assert "queue_dir" in messages[0]
    assert report["dropped"] == 2
    assert report["spool_preserved"] == 0


def test_a_shutdown_drop_kept_on_disk_stays_quiet(caplog: pytest.LogCaptureFixture) -> None:
    with tempfile.TemporaryDirectory() as spool:
        transport = _transport(spool_dir=spool)
        for index in range(2):
            transport.send({"event_id": f"e{index}"})
        with caplog.at_level(logging.WARNING, logger="strelton"):
            report = transport.close(1.0)
    assert _messages(caplog) == []
    assert report["spool_preserved"] == 2
    assert report["dropped"] == 0
    assert report["durable"] is True


def test_a_clean_shutdown_does_not_warn(caplog: pytest.LogCaptureFixture) -> None:
    transport = _transport()
    with caplog.at_level(logging.WARNING, logger="strelton"):
        report = transport.close(1.0)
    assert _messages(caplog) == []
    assert report["dropped"] == 0


def test_thread_mode_shutdown_drop_warns_too(caplog: pytest.LogCaptureFixture) -> None:
    transport = Transport(
        TransportConfig(
            endpoint=DEAD,
            mode="thread",
            batch_size=1,
            timeout=0.2,
            max_retries=0,
            client_reports=False,
        )
    )
    for index in range(2):
        transport.send({"event_id": f"e{index}"})
    with caplog.at_level(logging.WARNING, logger="strelton"):
        report = transport.close(0.5)
    messages = _messages(caplog)
    assert len(messages) == 1
    assert report["dropped"] >= 1
