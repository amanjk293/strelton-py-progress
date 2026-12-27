from __future__ import annotations

import contextlib

import pytest

import strelton

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


@pytest.fixture(autouse=True)
def _close_after_each():
    yield
    with contextlib.suppress(Exception):
        strelton.close(0.1)


@pytest.mark.parametrize(
    ("option", "value", "expected"),
    [
        ("queue_policy", "bogus", "drop_newest or drop_oldest"),
        ("wire_format", "xml", "auto, envelope or event"),
        ("mode", "weird", "at_exit, atexit, auto, dry_run, inline or thread"),
        ("wire_version", "3", "1, 2 or auto"),
        ("queue_encoding", "gzip", "auto, off or zlib"),
        ("envelope_type", "text/plain", "application media type"),
    ],
)
def test_invalid_option_value_names_the_option(option, value, expected):
    with pytest.raises(ValueError, match=f"invalid option '{option}'") as caught:
        strelton.init(dsn=DSN, dry_run=True, **{option: value})
    assert expected in str(caught.value)


def test_invalid_option_value_leaves_the_sdk_uninitialised():
    with pytest.raises(ValueError):
        strelton.init(dsn=DSN, dry_run=True, queue_policy="bogus")
    assert strelton._facade._state is None


def test_valid_option_values_still_initialise():
    events: list[dict] = []
    assert strelton.init(
        dsn=DSN,
        handler=events.append,
        queue_policy="drop_oldest",
        wire_format="event",
        mode="thread",
        queue_encoding="off",
        wire_version="2",
    )
    assert strelton.capture_message("accepted")
    strelton.flush(2.0)
    assert all(event.get("message") != "bogus" for event in events)


def test_integer_wire_version_is_accepted():
    assert strelton.init(dsn=DSN, dry_run=True, wire_version=2)
    state = strelton._facade._state
    assert state is not None
    assert state.transport.stats()["wire_version"] == 2


def test_invalid_mode_does_not_create_a_transport():
    with pytest.raises(ValueError, match="invalid option 'mode'"):
        strelton.init(dsn=DSN, dry_run=True, mode="inline-ish")
    assert strelton._facade._state is None
    assert strelton.capture_message("after failed init") is None
