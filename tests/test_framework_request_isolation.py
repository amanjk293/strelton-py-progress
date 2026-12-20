from __future__ import annotations

import asyncio
import io
import threading
from typing import Any

import pytest

import strelton


def _wsgi_call(app: Any, path: str, *, headers: dict[str, str] | None = None) -> int:
    from wsgiref.util import setup_testing_defaults

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "wsgi.input": io.BytesIO(b""),
    }
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    setup_testing_defaults(environ)
    status: dict[str, str] = {}

    def start_response(value: str, headers: list[tuple[str, str]], exc_info: Any = None) -> None:
        status["value"] = value

    body = b"".join(app(environ, start_response))
    assert body is not None
    return int(status["value"].split()[0])


def test_concurrent_flask_requests_do_not_share_request_scope() -> None:
    flask = pytest.importorskip("flask")
    from strelton.integrations.frameworks import flask_instrument

    app = flask.Flask(__name__)
    barrier = threading.Barrier(8, timeout=5)
    events: list[dict[str, Any]] = []
    errors: list[BaseException] = []

    @app.route("/work/<name>")
    def work(name: str) -> str:
        strelton.set_user({"id": name, "email": f"{name}@example.com"})
        strelton.set_tenant(name, name=f"Tenant {name}")
        barrier.wait()
        strelton.capture_message(f"request-{name}")
        return name

    instrumented = flask_instrument(app, handler=events.append, tracing=False)
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=False,
        default_integrations=False,
    )
    try:

        def request(name: str) -> None:
            try:
                assert _wsgi_call(instrumented, f"/work/{name}") == 200
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=request, args=(f"user-{index}",)) for index in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert not errors
        assert all(not thread.is_alive() for thread in threads)
    finally:
        strelton.close(1.0)

    messages = [event for event in events if event.get("message", "").startswith("request-")]
    assert len(messages) == 8
    for event in messages:
        name = event["message"].removeprefix("request-")
        assert event["user"]["id"] == name
        assert event["tags"]["tenant_id"] == name
        assert event["contexts"]["tenant"]["name"] == f"Tenant {name}"


def test_flask_request_continues_incoming_trace_context() -> None:
    flask = pytest.importorskip("flask")
    from strelton.integrations.frameworks import flask_instrument

    app = flask.Flask(__name__)

    @app.route("/checkout")
    def checkout() -> str:
        return "ok"

    events: list[dict[str, Any]] = []
    instrumented = flask_instrument(app, handler=events.append, tracing=True)
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    parent_span_id = "00f067aa0ba902b7"
    try:
        assert (
            _wsgi_call(
                instrumented,
                "/checkout",
                headers={
                    "traceparent": f"00-{trace_id}-{parent_span_id}-01",
                    "tracestate": "vendor=value",
                    "baggage": "tenant=acme",
                },
            )
            == 200
        )
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(1.0)

    spans = [event for event in events if event.get("event_type") == "span"]
    assert len(spans) == 1
    span = spans[0]
    assert span["trace_id"] == trace_id
    assert span["parent_span_id"] == parent_span_id
    assert span["sampled"] is True
    assert span["tracestate"] == "vendor=value"
    assert span["baggage"] == {"tenant": "acme"}


def test_flask_unsampled_incoming_trace_emits_no_span() -> None:
    flask = pytest.importorskip("flask")
    from strelton.integrations.frameworks import flask_instrument

    app = flask.Flask(__name__)

    @app.route("/checkout")
    def checkout() -> str:
        return "ok"

    events: list[dict[str, Any]] = []
    instrumented = flask_instrument(app, handler=events.append, tracing=True)
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    try:
        assert (
            _wsgi_call(
                instrumented,
                "/checkout",
                headers={
                    "traceparent": f"00-{'1' * 32}-{'2' * 16}-00",
                },
            )
            == 200
        )
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(1.0)

    assert [event for event in events if event.get("event_type") == "span"] == []


def test_asgi_request_continues_incoming_trace_context() -> None:
    from strelton.integrations.web import ASGIMiddleware

    events: list[dict[str, Any]] = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    instrumented = ASGIMiddleware(app, handler=events.append, tracing=True)
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    parent_span_id = "00f067aa0ba902b7"

    async def run() -> None:
        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            return None

        await instrumented(
            {
                "type": "http",
                "method": "GET",
                "path": "/checkout",
                "query_string": b"",
                "headers": [
                    (b"traceparent", f"00-{trace_id}-{parent_span_id}-01".encode()),
                    (b"tracestate", b"vendor=value"),
                    (b"baggage", b"tenant=acme"),
                ],
            },
            receive,
            send,
        )

    try:
        asyncio.run(run())
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(1.0)

    spans = [event for event in events if event.get("event_type") == "span"]
    assert len(spans) == 1
    span = spans[0]
    assert span["trace_id"] == trace_id
    assert span["parent_span_id"] == parent_span_id
    assert span["tracestate"] == "vendor=value"
    assert span["baggage"] == {"tenant": "acme"}
