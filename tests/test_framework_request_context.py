from __future__ import annotations

import asyncio
from typing import Any, ClassVar

import pytest


def _asgi_scope(query: bytes = b"expand=items&currency=EUR") -> dict[str, Any]:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/orders/48213",
        "raw_path": b"/orders/48213",
        "query_string": query,
        "root_path": "",
        "headers": [(b"host", b"parity.local"), (b"x-request-id", b"req-77")],
        "client": ("127.0.0.1", 5555),
        "server": ("parity.local", 443),
    }


def test_asgi_capture_carries_url_and_query_string():
    from strelton.integrations.web import ASGIMiddleware, _context_extra

    captured: list[dict[str, Any]] = []

    async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
        captured.append(_context_extra())

    middleware = ASGIMiddleware(
        app, handler=lambda event: None, tracing=False, auto=True
    )

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        return None

    asyncio.run(middleware(_asgi_scope(), receive, send))

    request = captured[0]["request"]
    assert request["url"] == (
        "https://parity.local/orders/48213?expand=<redacted>&currency=<redacted>"
    ), "ASGI capture must build the same url the WSGI path does"
    assert request["query_string"] == "expand=<redacted>&currency=<redacted>"
    assert request["method"] == "GET"
    assert request["headers"]["host"] == "parity.local"


def test_django_signal_connects_without_wsgi_application():
    pytest.importorskip("django")
    from strelton.integrations import frameworks, frameworks_auto

    if "django" in frameworks._INSTRUMENTED:
        pytest.skip("django already instrumented in this process")

    frameworks_auto.install_framework_auto(enabled=True)
    assert "django" in frameworks._INSTRUMENTED, (
        "auto installation must connect got_request_exception even when no app is "
        "built through get_wsgi_application"
    )


def test_django_factory_middleware_is_marked_auto(monkeypatch):
    django = pytest.importorskip("django")
    from strelton.integrations import frameworks, frameworks_auto

    calls: dict[str, Any] = {}

    class Recorder:
        def __init__(self, app: Any, **kwargs: Any) -> None:
            calls.update(kwargs)
            self.app = app

        def __call__(self, *args: Any, **kwargs: Any) -> Any:
            return []

    monkeypatch.setattr(frameworks, "WSGIMiddleware", Recorder)
    monkeypatch.setattr(frameworks, "ASGIMiddleware", Recorder)
    monkeypatch.setattr(frameworks_auto, "_HANDLER", None)
    monkeypatch.setattr(frameworks_auto, "_TRACING", None)
    monkeypatch.setattr(
        django.core.wsgi, "get_wsgi_application", lambda *a, **k: object()
    )
    monkeypatch.setattr(
        django.core.asgi, "get_asgi_application", lambda *a, **k: object()
    )

    frameworks_auto._install_django()
    django.core.wsgi.get_wsgi_application()

    assert calls.get("auto") is True, (
        "auto-instrumented django must gate request events the way flask does"
    )
    assert calls.get("framework") == "django"


class _MountRelativeRequest:
    """WSGI request shape used by cherrypy: only path_info/script_name/base exist."""

    method = "GET"
    path_info = "/48213"
    script_name = "/orders"
    query_string = "expand=items&currency=EUR"
    base = "http://parity.local"
    scheme = "http"
    content_length = 0
    content_type = ""
    headers: ClassVar[dict[str, str]] = {"Host": "parity.local"}

    def __iter__(self) -> Any:
        return iter(self.headers.items())


def test_request_fields_rebuild_path_and_url_for_mount_relative_requests():
    from strelton.integrations.frameworks import _request_fields

    fields = _request_fields(_MountRelativeRequest(), route="/orders/<order_id>")
    request = fields["request"]
    assert request["path"] == "/orders/48213"
    assert request["url"] == (
        "http://parity.local/orders/48213?expand=<redacted>&currency=<redacted>"
    )
    assert request["query_string"] == "expand=<redacted>&currency=<redacted>"
    assert request["headers"]["host"] == "parity.local"
    assert fields["transaction"] == "GET /orders/<order_id>"


class _AbsoluteUrl:
    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return self._value


class _UrlObjectRequest:
    """aiohttp hands the SDK a yarl.URL rather than a str."""

    method = "GET"
    path = "/orders/48213"
    query_string = "expand=items"
    url = _AbsoluteUrl("http://127.0.0.1:8080/orders/48213?expand=items")
    scheme = "http"
    content_length = 0
    content_type = ""
    headers: ClassVar[dict[str, str]] = {"Host": "127.0.0.1:8080"}


class _HostOnlyRequest:
    """tornado exposes host/path/query but no absolute url."""

    method = "GET"
    path = "/orders/48213"
    query = "expand=items"
    host = "parity.local"
    content_length = 0
    content_type = ""
    headers: ClassVar[dict[str, str]] = {"Host": "parity.local", "X-Forwarded-Proto": "https"}

    def __iter__(self) -> Any:
        return iter(self.headers.items())


def test_request_fields_accept_url_objects():
    from strelton.integrations.frameworks import _request_fields

    fields = _request_fields(_UrlObjectRequest())
    assert fields["request"]["url"] == "http://127.0.0.1:8080/orders/48213?expand=<redacted>"


def test_request_fields_compose_url_from_host_and_forwarded_proto():
    from strelton.integrations.frameworks import _request_fields

    fields = _request_fields(_HostOnlyRequest())
    request = fields["request"]
    assert request["url"] == "https://parity.local/orders/48213?expand=<redacted>"
    assert request["query_string"] == "expand=<redacted>"
    assert request["path"] == "/orders/48213"


def test_scope_request_rebuilds_fields_for_asgi_hooks():
    from strelton.integrations.frameworks import _request_fields, _ScopeRequest

    scope = {
        "type": "http",
        "scheme": "https",
        "method": "POST",
        "path": "/orders/48213",
        "root_path": "",
        "query_string": b"expand=items",
        "headers": [
            (b"host", b"parity.local"),
            (b"content-type", b"application/json"),
            (b"content-length", b"17"),
        ],
        "client": ("203.0.113.7", 4444),
        "server": ("parity.local", 443),
    }
    fields = _request_fields(_ScopeRequest(scope), route="/orders/{order_id}")
    request = fields["request"]
    assert request["url"] == "https://parity.local/orders/48213?expand=<redacted>"
    assert request["method"] == "POST"
    assert request["query_string"] == "expand=<redacted>"
    assert request["headers"]["host"] == "parity.local"
    assert request["client_ip"] == "203.0.113.7"
    assert request["body"]["length"] == 17
    assert request["body"]["content_type"] == "application/json"
    assert fields["transaction"] == "POST /orders/{order_id}"


def test_asgi_request_event_reports_route_template_not_path():
    from strelton.integrations.web import ASGIMiddleware

    events: list[dict[str, Any]] = []

    class Route:
        path = "/orders/{order_id}"

    async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
        scope["route"] = Route()
        raise ValueError("dispatch failed")

    middleware = ASGIMiddleware(app, handler=events.append, tracing=False)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        return None

    with pytest.raises(ValueError):
        asyncio.run(middleware(_asgi_scope(), receive, send))

    assert events and events[0]["route"] == "/orders/{order_id}", (
        "a path parameter must not leak into the route/transaction name"
    )


def test_refresh_route_updates_request_context_and_event():
    from strelton.integrations import web

    class Route:
        path = "/orders/{order_id}"

    scope = _asgi_scope()
    scope["route"] = Route()
    event: dict[str, Any] = {"route": "/orders/48213", "method": "GET"}
    with web.request_context(method="GET", path="/orders/48213", route="/orders/48213"):
        web._refresh_route(event, scope, None)
        context = web.current_request_context()
    assert event["route"] == "/orders/{order_id}"
    assert context["route"] == "/orders/{order_id}"


def test_tornado_route_recovers_template_from_matched_rule():
    import re

    from strelton.integrations.frameworks import _tornado_route

    class Request:
        path = "/orders/48213"

    class Matcher:
        regex = re.compile("/orders/(?P<order_id>[^/]+)$")

    class Rule:
        matcher = Matcher()

    class Router:
        rules: ClassVar[list[Rule]] = [Rule()]

    class Handler:
        request = Request()
        application = type("App", (), {"wildcard_router": Router()})()

    assert _tornado_route(Handler()) == "/orders/{order_id}"


def test_cherrypy_route_names_the_segments_it_passed_as_arguments():
    from strelton.integrations.frameworks import _cherrypy_route

    class Orders:
        def default(self, order_id: str = "") -> None: ...

        def show(self, order_id: str, slug: str) -> None: ...

    orders = Orders()

    class Request:
        pass

    def route(call, args, path):
        request = Request()
        request._strelton_call = (call, args)
        return _cherrypy_route(request, path)

    assert route(orders.default, ("48213",), "/orders/48213") == "/orders/{order_id}"
    assert route(orders.show, ("7", "blue"), "/orders/show/7/blue") == (
        "/orders/show/{order_id}/{slug}"
    )
    assert route(orders.show, ("7",), "/orders/show/7") == "/orders/show/{order_id}"
    assert route(orders.default, ("1", "2"), "/orders/1/2") == "/orders/1/2"
    assert route(None, ("1",), "/orders/1") == "/orders/1"
    assert route(orders.default, (), "/orders") == "/orders"


def test_tornado_route_names_positional_groups():
    import re

    from strelton.integrations.frameworks import _tornado_route

    class Request:
        path = "/orders/48213"

    class Matcher:
        regex = re.compile("/orders/([^/]+)$")

    class Rule:
        matcher = Matcher()

    class Router:
        rules: ClassVar[list[Rule]] = [Rule()]

    class Handler:
        request = Request()
        application = type("App", (), {"wildcard_router": Router()})()

    assert _tornado_route(Handler()) == "/orders/{arg}"


def test_route_from_scope_prefers_path_template():
    from strelton.integrations.web import _route_from_scope

    assert _route_from_scope({"path_template": "/orders/{order_id:str}"}, "/orders/1") == (
        "/orders/{order_id:str}"
    )
    handler = type("H", (), {"paths": {"/orders/{order_id:str}"}})()
    assert _route_from_scope({"route_handler": handler}, "/orders/1") == (
        "/orders/{order_id:str}"
    )
    assert _route_from_scope({}, "/orders/1") == "/orders/1"


def test_scrub_query_redacts_mapping_values():
    from strelton.integrations.web import _scrub_query

    assert _scrub_query({"expand": ["items"], "currency": ["EUR"]}) == (
        "expand=<redacted>&currency=<redacted>"
    )


def test_headers_decodes_byte_pairs():
    from strelton.integrations.frameworks import _headers

    class Request:
        headers: ClassVar[dict[str, Any]] = {"items": None}

        def __init__(self) -> None:
            self.headers = self

        def items(self):
            return [(b"Host", b"parity.local"), (b"X-Request-Id", b"req-77")]

    assert _headers(Request()) == {"host": "parity.local", "x-request-id": "req-77"}


def test_blacksheep_route_uses_matched_template():
    pytest.importorskip("blacksheep")
    from blacksheep import Application

    from strelton.integrations.frameworks import _blacksheep_route

    app = Application()

    @app.router.get("/orders/{order_id}")
    async def order(order_id: str) -> None:
        return None

    assert _blacksheep_route(app, "/orders/48213") == "/orders/{order_id}"
    assert _blacksheep_route(app, "/missing") == "/missing"
