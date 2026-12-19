from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any, Callable

import pytest

import strelton

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from ingest.simulator import IngestServer

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _init(events: list[dict[str, Any]], **options: Any) -> None:
    options.setdefault("handler", events.append)
    assert strelton.init(dsn=DSN, dry_run=True, dedupe_window=0, **options)


def _raise(_: dict[str, Any], __: dict[str, Any]) -> Any:
    raise RuntimeError("hook failed")


@pytest.mark.parametrize("hook", [_raise, lambda event, hint: "not-a-dict"])
def test_scrubber_failure_drops_event(hook: Callable[[dict[str, Any]], Any]) -> None:
    events: list[dict[str, Any]] = []
    _init(events, event_scrubber=hook)
    try:
        strelton.capture_message("secret message")
    finally:
        strelton.close()
    assert events == []


@pytest.mark.parametrize("hook", [_raise, lambda event, hint: "not-a-dict"])
def test_before_send_failure_drops_event(hook: Callable[[dict[str, Any]], Any]) -> None:
    events: list[dict[str, Any]] = []
    _init(events, before_send=hook)
    try:
        strelton.capture_message("secret message")
    finally:
        strelton.close()
    assert events == []


def test_processor_none_drops_event() -> None:
    events: list[dict[str, Any]] = []
    _init(events, event_processors=(lambda event, hint: None,))
    try:
        strelton.capture_message("secret message")
    finally:
        strelton.close()
    assert events == []


def test_finalization_order_is_redact_process_before_send_handler() -> None:
    events: list[dict[str, Any]] = []
    order: list[str] = []

    def processor(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
        order.append("processor")
        assert "hunter2" not in str(event)
        return event

    def before_send(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
        order.append("before_send")
        assert "hunter2" not in str(event)
        return event

    def handler(event: dict[str, Any]) -> None:
        order.append("handler")
        assert "hunter2" not in str(event)
        events.append(event)

    _init(
        events,
        event_processors=(processor,),
        before_send=before_send,
        handler=handler,
    )
    try:
        strelton.capture_message("password=hunter2")
    finally:
        strelton.close()
    assert order == ["processor", "before_send", "handler"]
    assert events


def test_async_handler_never_sees_known_secrets_across_event_types() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    try:
        strelton.add_breadcrumb(message="password=hunter2")
        strelton.set_extra("custom", {"token": "hunter2"})
        strelton.capture_message("message password=hunter2")
        strelton.capture_log("log password=hunter2")
        try:
            raise ValueError("exception password=hunter2")
        except ValueError as exc:
            strelton.capture_exception(exc)
        strelton.add_attachment(b"hunter2", filename="hunter2.txt")
        strelton.flush(1.0)
    finally:
        strelton.close()
    serialized = str(events)
    assert events
    assert "hunter2" not in serialized
    assert "[Filtered]" in serialized


def test_async_handler_runs_off_the_capture_thread_and_sees_redacted_data() -> None:
    server = IngestServer().start()
    threads: list[str] = []
    seen: list[dict[str, Any]] = []

    def handler(event: dict[str, Any]) -> None:
        threads.append(threading.current_thread().name)
        seen.append(event)

    try:
        assert strelton.init(
            dsn=f"http://bra_test_{'t' * 24}@127.0.0.1:{server.port}/1",
            mode="thread",
            compress=False,
            batch_size=1,
            handler=handler,
            dedupe_window=0,
            strict=True,
        )
        try:
            strelton.capture_message("password=hunter2")
            assert strelton.flush(10.0) is True
        finally:
            strelton.close(1.0)
    finally:
        server.stop()
    assert threads
    assert threads[0] != threading.current_thread().name
    assert seen
    assert "hunter2" not in str(seen)


def test_processor_exception_does_not_drop_event() -> None:
    events: list[dict[str, Any]] = []

    def processor(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("processor failed")

    _init(events, event_processors=(processor,))
    try:
        strelton.capture_message("still delivered")
    finally:
        strelton.close()
    assert events


def test_handler_exception_does_not_drop_event() -> None:
    seen: list[dict[str, Any]] = []

    def handler(event: dict[str, Any]) -> None:
        seen.append(event)
        raise RuntimeError("handler failed")

    _init([], handler=handler)
    try:
        strelton.capture_message("still delivered")
    finally:
        strelton.close()
    assert seen
