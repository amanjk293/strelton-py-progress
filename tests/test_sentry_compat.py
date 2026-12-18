from __future__ import annotations

from typing import get_origin

import strelton
import strelton.compat.sentry_sdk as sentry_sdk
from strelton.compat.sentry_sdk.integrations.django import DjangoIntegration
from strelton.compat.sentry_sdk.integrations.flask import FlaskIntegration

DSN = "https://bra_test_" + "c" * 24 + "@localhost/1"


def _reset() -> None:
    sentry_sdk.close(0.1)


def test_sentry_compat_exports_common_api() -> None:
    assert callable(sentry_sdk.init)
    assert callable(sentry_sdk.capture_exception)
    assert callable(sentry_sdk.capture_message)
    assert callable(sentry_sdk.start_transaction)
    assert callable(sentry_sdk.start_span)
    assert sentry_sdk.integrations.DjangoIntegration is DjangoIntegration
    assert sentry_sdk.integrations.FlaskIntegration is FlaskIntegration
    assert DjangoIntegration().identifier == "django"
    assert sentry_sdk.consts.SDK_NAME == "strelton"
    assert get_origin(sentry_sdk.types.Event) is dict
    assert sentry_sdk.transport.Transport is strelton.Transport


def test_sentry_compat_init_captures_and_maps_options() -> None:
    events: list[dict] = []
    callbacks: list[bool] = []
    sentry_sdk.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        include_local_variables=True,
        environment="test",
        release="1.0",
        integrations=[DjangoIntegration()],
    )
    try:
        assert sentry_sdk.is_initialized()
        with sentry_sdk.push_scope() as scope:
            scope.set_tag("tenant", "acme")
            scope.set_user({"id": "u1"})
            scope.set_http_status(500)
            scope.set_measurement("db", 12.5, "millisecond")
            try:
                raise RuntimeError("compat boom")
            except RuntimeError as exc:
                event_id = sentry_sdk.capture_exception(exc)
            assert event_id
            assert sentry_sdk.last_event_id() == event_id
        with (
            sentry_sdk.start_transaction(name="GET /compat", op="http.server"),
            sentry_sdk.start_span(op="db", description="select"),
        ):
            pass
        assert sentry_sdk.flush(2.0, callbacks.append) is True
        assert callbacks == [True]
    finally:
        _reset()
    exception = next(event for event in events if event.get("event_type") == "exception")
    assert exception["tags"]["tenant"] == "acme"
    assert exception["user"]["id"] == "u1"
    assert any(frame.get("locals") for frame in exception["frames"])


def test_sentry_compat_uses_standard_sentry_envelope_media_type() -> None:
    import strelton._facade as facade

    sentry_sdk.init(dsn=DSN, dry_run=True)
    try:
        assert (
            facade._state.transport._config.envelope_type
            == "application/x-sentry-envelope"
        )
    finally:
        _reset()


def test_sentry_compat_hub_and_message() -> None:
    events: list[dict] = []
    sentry_sdk.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        tracing=False,
    )
    try:
        hub = sentry_sdk.Hub()
        hub.add_breadcrumb({"category": "ui", "message": "click"})
        assert hub.capture_message("hello", "warning")
        assert sentry_sdk.flush(2.0) is True
    finally:
        _reset()
    message = next(event for event in events if event.get("event_type") == "message")
    assert message["level"] == "warning"
    assert message["breadcrumbs"][-1]["message"] == "click"
