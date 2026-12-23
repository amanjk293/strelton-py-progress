import asyncio
import json
import sqlite3
import subprocess
import sys
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from strelton.frameworks import (
    ASGI_FRAMEWORKS,
    WSGI_FRAMEWORKS,
    detect_framework,
    instrument_framework,
)
from strelton.integrations.db import (
    instrument_elasticsearch,
    instrument_sqlite3,
)
from strelton.integrations.otel_bridge import (
    OTelBridge,
    OTLPHTTPExporter,
    otlp_logs_payload,
    otlp_metrics_payload,
    otlp_traces_payload,
    to_otel_log,
    to_otel_metric,
)
from strelton.integrations.registry import (
    detect_active_integrations,
    integration_health,
    integration_status,
)
from strelton.integrations.web import (
    asgi_middleware,
    capture_background,
    wsgi_middleware,
)
from strelton.observability.tracing import configure_tracing, instrument_http, set_http_sink


def test_wsgi_middleware_without_handler_uses_global_capture():
    import strelton

    events = []
    strelton.init(
        dsn="https://bra_test_" + "a" * 32 + "@localhost/1",
        handler=events.append,
        dry_run=True,
        mode="inline",
        tracing=False,
        request_events=True,
    )

    def app(environ, start_response):
        start_response("200 OK", [("content-type", "text/plain")])
        return [b"ok"]

    try:
        middleware = wsgi_middleware(app, tracing=False)
        assert middleware(
            {"REQUEST_METHOD": "GET", "PATH_INFO": "/health"}, lambda *_: None
        ) == [b"ok"]
    finally:
        strelton.close()
    assert any(event.get("type") == "request" for event in events)


def test_wsgi_correlation_route_and_slow():
    events = []

    def app(environ, start_response):
        start_response("200 OK", [("content-type", "text/plain")])
        return [b"ok"]

    middleware = wsgi_middleware(app, handler=events.append, tracing=False, slow_ms=0)
    statuses = []

    def start_response(status, headers, exc_info=None):
        statuses.append((status, headers))

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/orders/1",
        "HTTP_X_REQUEST_ID": "req-123",
        "strelton.route": "/orders/{id}",
    }
    assert middleware(environ, start_response) == [b"ok"]
    event = events[-1]
    assert event["request_id"] == "req-123"
    assert event["correlation_id"] == "req-123"
    assert event["route"] == "/orders/{id}"
    assert event["status"] == 200
    assert event["slow"] is True
    assert any(name == "x-request-id" and value == "req-123" for name, value in statuses[0][1])


def test_asgi_route_websocket_and_lifespan():
    events = []

    async def app(scope, receive, send):
        if scope["type"] == "http":
            scope["route"] = "/users/{id}"
            await send({"type": "http.response.start", "status": 201, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})
        elif scope["type"] == "websocket":
            await send({"type": "websocket.accept"})
            await send({"type": "websocket.close", "code": 1000})
        else:
            await send({"type": "lifespan.startup.complete"})
            await receive()
            await send({"type": "lifespan.shutdown.complete"})

    middleware = asgi_middleware(app, handler=events.append, tracing=False, slow_ms=0)

    async def receive():
        return {"type": "lifespan.shutdown"}

    async def send(message):
        return None

    async def run():
        await middleware(
            {
                "type": "http",
                "method": "GET",
                "path": "/users/1",
                "headers": [(b"x-correlation-id", b"corr-1")],
            },
            receive,
            send,
        )
        await middleware({"type": "websocket", "path": "/ws"}, receive, send)
        await middleware({"type": "lifespan"}, receive, send)

    asyncio.run(run())
    http_event, ws_event, lifespan_event = events[-3:]
    assert http_event["request_id"] == "corr-1"
    assert http_event["route"] == "/users/{id}"
    assert http_event["status"] == 201
    assert ws_event["type"] == "websocket"
    assert ws_event["status"] == 1000
    assert lifespan_event["type"] == "lifespan"
    assert lifespan_event["phase"] == "shutdown"
    assert lifespan_event["status"] == 200


def test_background_capture_sync_and_async():
    events = []

    @capture_background(handler=events.append)
    def fail():
        raise RuntimeError("sync")

    with pytest.raises(RuntimeError):
        fail()
    assert events[-1]["exception"]["type"] == "RuntimeError"

    @capture_background(handler=events.append)
    async def async_fail():
        raise ValueError("async")

    with pytest.raises(ValueError):
        asyncio.run(async_fail())
    assert events[-1]["exception"]["type"] == "ValueError"


def test_framework_registry_and_helpers():
    assert {"litestar", "blacksheep", "robyn", "reflex"} <= set(ASGI_FRAMEWORKS)
    assert {"falcon", "pyramid", "cherrypy", "hug"} <= set(WSGI_FRAMEWORKS)
    assert detect_framework(["litestar"]) == "litestar"
    for name in ("litestar", "falcon", "pyramid", "quart", "bottle", "cherrypy", "hug"):
        assert callable(instrument_framework(lambda *args: None, name, tracing=False))


def test_sqlite_and_search_proxies():
    connection = instrument_sqlite3(sqlite3.connect(":memory:"))
    connection.execute("CREATE TABLE t (id INTEGER, name TEXT)")
    connection.execute("INSERT INTO t VALUES (?, ?)", (1, "a"))
    connection.commit()
    rows = connection.cursor().execute("SELECT * FROM t").fetchall()
    assert rows == [(1, "a")]
    connection.close()

    calls = []

    class Client:
        def search(self, index, body):
            calls.append((index, body))
            return {"hits": {"total": {"value": 1}}}

    client = instrument_elasticsearch(Client(), target="cluster")
    result = client.search("users", {"query": {"match_all": {}}})
    assert result["hits"]["total"]["value"] == 1
    assert calls == [("users", {"query": {"match_all": {}}})]


def test_otel_metrics_logs_and_otlp_payloads():
    metric = to_otel_metric(
        {
            "name": "http.server.duration",
            "type": "histogram",
            "value": 12.5,
            "count": 2,
            "sum": 25.0,
        }
    )
    assert metric["type"] == "histogram"
    assert metric["count"] == 2
    log = to_otel_log({"message": "hello", "level": "error", "trace_id": "a" * 32})
    assert log["severity_number"] == 17
    assert log["trace_id"] == "a" * 32

    span = {
        "trace_id": "a" * 32,
        "span_id": "b" * 16,
        "name": "GET /",
        "op": "server",
        "start_time": 1.0,
        "end_time": 1.1,
        "attributes": {"http.method": "GET"},
        "status": "ok",
    }
    traces = otlp_traces_payload([span], resource={"service.name": "api"})
    assert traces["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"] == "a" * 32
    metrics = otlp_metrics_payload([metric])
    metric_name = metrics["resourceMetrics"][0]["scopeMetrics"][0]["metrics"][0]["name"]
    assert metric_name == "http.server.duration"
    logs = otlp_logs_payload([{"message": "hello"}])
    log_body = logs["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["body"]
    assert log_body["stringValue"] == "hello"

    bridge = OTelBridge(metric_exporter=lambda payload: None, log_exporter=lambda payload: None)
    assert bridge.export_metric({"name": "m", "value": 1}) is not None
    assert bridge.export_log({"message": "m"}) is not None
    assert bridge.all_stats()["metrics_exported"] == 1
    assert bridge.all_stats()["logs_exported"] == 1


def test_otlp_http_exporter_posts_json():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("content-length", "0"))
            received.append((self.path, json.loads(self.rfile.read(length))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        exporter = OTLPHTTPExporter(f"http://127.0.0.1:{server.server_port}")
        assert exporter.send_logs([{"message": "hello"}]) is True
    finally:
        server.shutdown()
        server.server_close()
    assert received[0][0] == "/v1/logs"
    payload = received[0][1]
    assert payload["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]["body"] == {
        "stringValue": "hello"
    }


def test_http_client_event_capture():
    pytest.importorskip("requests")
    events = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        import requests

        configure_tracing(False)
        set_http_sink(events.append)
        instrument_http()
        url = f"http://127.0.0.1:{server.server_port}/health?token=secret"
        response = requests.get(url, timeout=2)
        assert response.status_code == 204
    finally:
        server.shutdown()
        server.server_close()
        set_http_sink(None)
    assert events
    assert events[-1]["type"] == "http_client"
    assert events[-1]["status"] == 204
    assert "token" not in events[-1]["url"]


def test_integration_registry_health():
    pytest.importorskip("requests")
    health = integration_health()
    assert health["total"] == len(health["rows"])
    assert "requests" in health["installed"]
    assert integration_status("requests")["installed"] is True
    assert integration_status("missing-package")["known"] is False
    assert isinstance(detect_active_integrations(), list)


def test_ai_module_auto_instrumentation():
    from types import SimpleNamespace

    from strelton.ai.ai import instrument_ai_modules

    def create(**kwargs):
        return SimpleNamespace(
            model="gpt-test",
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=4),
            choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="ok"))],
        )

    module = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    wrapped = instrument_ai_modules({"openai": module})
    assert "chat.completions.create" in wrapped
    result = module.chat.completions.create(model="gpt-test", messages=[])
    assert result.model == "gpt-test"


def test_http_instrumentation_handles_late_import():
    pytest.importorskip("requests")
    script = textwrap.dedent(
        """
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        import strelton

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                return None

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        events = []
        key = "bra_test_" + "a" * 32
        strelton.init(
            dsn=f"https://{key}@strelton.io/1",
            handler=events.append,
            dry_run=True,
            tracing=False,
        )
        import requests

        response = requests.get(
            f"http://127.0.0.1:{server.server_port}/late?token=secret",
            timeout=2,
        )
        strelton.flush(timeout=2.0)
        server.shutdown()
        server.server_close()
        assert response.status_code == 204
        assert any(
            event.get("type") == "http_client" and event.get("status") == 204
            for event in events
        )
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_http_client_error_event():
    pytest.importorskip("requests")
    events = []
    configure_tracing(False)
    set_http_sink(events.append)
    instrument_http()
    try:
        import requests

        with pytest.raises(requests.exceptions.ConnectionError):
            requests.get("http://127.0.0.1:1/unreachable", timeout=0.2)
    finally:
        set_http_sink(None)
    assert events
    assert events[-1]["type"] == "http_client"
    assert events[-1]["error_type"]
