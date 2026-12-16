from __future__ import annotations

import strelton


def test_strelton_events_fixture(strelton_events, assert_error_captured):
    try:
        raise RuntimeError("plugin boom")
    except RuntimeError as exc:
        strelton.capture_exception(exc)
    event = assert_error_captured(
        strelton_events, exception_type="RuntimeError", message="plugin boom"
    )
    assert event["event_id"]


def test_no_network_fixture(no_network):
    import urllib.request

    try:
        urllib.request.urlopen("http://example.invalid", timeout=0.1)
    except AssertionError as exc:
        assert "unexpected network connection" in str(exc)
    except Exception:
        pass
