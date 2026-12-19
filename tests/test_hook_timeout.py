from __future__ import annotations

import time

import strelton

DSN = "https://bra_test_" + "e" * 24 + "@localhost/1"


def test_slow_before_send_is_bounded_and_event_is_kept() -> None:
    events: list[dict] = []

    def slow(event: dict, hint: dict) -> dict:
        time.sleep(0.2)
        return event

    strelton.init(dsn=DSN, dry_run=True, handler=events.append, hook_timeout=0.01)
    try:
        started = time.perf_counter()
        strelton.capture_event({"type": "message", "message": "kept"})
        elapsed = time.perf_counter() - started
    finally:
        strelton.close(0.1)
    assert elapsed < 0.15
    assert events[0]["message"] == "kept"


def test_raising_before_send_drops_event_with_timeout_enabled() -> None:
    events: list[dict] = []

    def broken(event: dict, hint: dict) -> dict:
        raise RuntimeError("hook failed")

    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        hook_timeout=0.5,
        before_send=broken,
    )
    try:
        strelton.capture_event({"type": "message", "message": "must not leak"})
    finally:
        strelton.close(0.1)
    assert events == []


def test_event_processors_run_before_before_send() -> None:
    events: list[dict] = []

    def processor(event: dict, hint: dict) -> dict:
        event["processed"] = True
        return event

    def before_send(event: dict, hint: dict) -> dict:
        assert event["processed"] is True
        return event

    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        event_processors=[processor],
        before_send=before_send,
    )
    try:
        strelton.capture_event({"type": "message", "message": "processed"})
    finally:
        strelton.close(0.1)
    assert events[0]["processed"] is True


def test_event_processor_none_drops_event() -> None:
    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        event_processors=[lambda event, hint: None],
    )
    try:
        strelton.capture_event({"type": "message", "message": "dropped"})
    finally:
        strelton.close(0.1)
    assert events == []


def test_slow_before_breadcrumb_is_bounded() -> None:
    def slow(crumb: dict, hint: dict) -> dict:
        time.sleep(0.2)
        return crumb

    strelton.init(dsn=DSN, dry_run=True, before_breadcrumb=slow, hook_timeout=0.01)
    try:
        started = time.perf_counter()
        strelton.add_breadcrumb(category="ui", message="click")
        elapsed = time.perf_counter() - started
        breadcrumbs = strelton.get_breadcrumbs()
    finally:
        strelton.close(0.1)
    assert elapsed < 0.15
    assert breadcrumbs[-1]["message"] == "click"
