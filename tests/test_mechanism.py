from __future__ import annotations

import strelton
from strelton import _facade

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _init(events: list[dict]) -> None:
    strelton.init(dsn=DSN, dry_run=True, handler=events.append, strict=True)


def test_manual_capture_is_marked_handled() -> None:
    events: list[dict] = []
    _init(events)
    try:
        try:
            raise RuntimeError("manual")
        except Exception as exc:
            strelton.capture_exception(exc)
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert events[0]["mechanism"] == {"type": "manual", "handled": True}


def test_hook_capture_is_marked_unhandled() -> None:
    events: list[dict] = []
    _init(events)
    try:
        state = _facade._state
        assert state is not None
        exc = RuntimeError("unhandled")
        state.hooks._emit(exc, "excepthook")
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert events[0]["mechanism"] == {"type": "excepthook", "handled": False}


def test_capture_message_mechanism_is_handled() -> None:
    events: list[dict] = []
    _init(events)
    try:
        strelton.capture_message("hello")
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert events[0]["mechanism"] == {"type": "manual", "handled": True}
