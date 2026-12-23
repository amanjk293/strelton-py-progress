from __future__ import annotations

import asyncio
from typing import Any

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
    headers = {"Host": "parity.local"}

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
    headers = {"Host": "127.0.0.1:8080"}


class _HostOnlyRequest:
    """tornado exposes host/path/query but no absolute url."""

    method = "GET"
    path = "/orders/48213"
    query = "expand=items"
    host = "parity.local"
    content_length = 0
    content_type = ""
    headers = {"Host": "parity.local", "X-Forwarded-Proto": "https"}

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
