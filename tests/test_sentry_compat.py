from __future__ import annotations

from strelton.compat import sentry_sdk

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _events() -> list[dict]:
    events: list[dict] = []
    sentry_sdk.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
    )
    return events


def test_sentry_compat_init_and_capture():
    events = _events()
    try:
        message_id = sentry_sdk.capture_message("hello", level="warning")
        error_id = sentry_sdk.capture_exception(RuntimeError("boom"))
        sentry_sdk.flush(1.0)
        assert message_id and error_id
        types = {event.get("type") for event in events}
        assert "message" in types
        assert "RuntimeError" in types
    finally:
        sentry_sdk.close(0.1)


def test_sentry_compat_scope_and_breadcrumbs():
    events = _events()
    try:
        sentry_sdk.set_tag("release_channel", "canary")
        sentry_sdk.set_user({"id": "u1"})
        sentry_sdk.set_context("tenant", {"id": "t1"})
        sentry_sdk.set_extra("feature", "x")
        sentry_sdk.add_breadcrumb(message="clicked", category="ui")
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("inner", "1")
            sentry_sdk.capture_message("scoped")
        sentry_sdk.flush(1.0)
        scoped = [event for event in events if event.get("message") == "scoped"]
        assert scoped
        assert scoped[0]["tags"]["release_channel"] == "canary"
        assert scoped[0]["user"]["id"] == "u1"
        assert scoped[0]["contexts"]["tenant"]["id"] == "t1"
        assert scoped[0]["extra"]["feature"] == "x"
    finally:
        sentry_sdk.close(0.1)


def test_sentry_compat_transactions_and_integrations():
    events = _events()
    try:
        transaction = sentry_sdk.start_transaction(name="checkout", op="http.server")
        with sentry_sdk.start_span(op="db", name="select") as span:
            span.set_attribute("db.system", "sqlite")
        transaction.finish()
        sentry_sdk.flush(1.0)
        assert any(event.get("type") == "span" for event in events)
        assert sentry_sdk.integrations.django.DjangoIntegration is not None
        assert sentry_sdk.Hub.current_hub() is sentry_sdk.Hub.current
    finally:
        sentry_sdk.close(0.1)


def test_sentry_compat_accepts_sentry_only_options():
    events = _events()
    try:
        sentry_sdk.init(
            dsn=DSN,
            dry_run=True,
            handler=events.append,
            auto_session_tracking=False,
            request_bodies="never",
            ignore_errors=[ValueError],
        )
        assert sentry_sdk.is_initialized()
    finally:
        sentry_sdk.close(0.1)


def test_sentry_compat_maps_transaction_hook_and_locals():
    events = _events()
    try:
        sentry_sdk.init(
            dsn=DSN,
            dry_run=True,
            handler=events.append,
            before_send_transaction=lambda event, hint: event,
            with_locals=True,
            enable_logs=True,
        )
        assert sentry_sdk.is_initialized()
    finally:
        sentry_sdk.close(0.1)
