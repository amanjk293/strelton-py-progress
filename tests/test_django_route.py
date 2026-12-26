"""django's request events report the resolver route, not the URL, on WSGI and on ASGI.

`install_django()` already patched the exception receiver to read `resolver_match`, but the
request event is built by the middleware before dispatch, so it carried `/orders/7`. The
WSGI handler is wrapped through `get_response`, the ASGI one through `get_response_async`,
and each stamps the resolver route into the mapping the middleware reads on the way out.
"""

from __future__ import annotations

import time

import pytest


def _dsn() -> str:
    return "https://bra_test_" + "f" * 24 + "@localhost/1"


def _django_ready() -> None:
    django = pytest.importorskip("django")
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            ALLOWED_HOSTS=["*"],
            ROOT_URLCONF=__name__,
            SECRET_KEY="test",
            MIDDLEWARE=[],
            INSTALLED_APPS=[],
            DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        )
        django.setup()
    settings.DEBUG = False
    settings.ALLOWED_HOSTS = ["*"]
    settings.ROOT_URLCONF = __name__


def _get(app: object, path: str) -> int:
    from werkzeug.test import Client

    return Client(app).get(path).status_code


def _asgi_get(app: object, path: str) -> int:
    import asyncio

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"testserver"), (b"x-request-id", b"req-1")],
        "client": ("127.0.0.1", 5555),
        "server": ("testserver", 80),
    }
    sent: dict[str, int] = {}
    body_sent = False

    async def receive() -> dict:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.sleep(0.05)
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.setdefault("status", int(message.get("status") or 0))

    async def run() -> None:
        try:
            await app(scope, receive, send)
        except BaseException:
            sent.setdefault("raised", 1)

    asyncio.run(run())
    return sent.get("status", 0)


def _settle(events: list[dict], count: int) -> list[dict]:
    import strelton

    deadline = time.time() + 10.0
    while time.time() < deadline and len(events) < count:
        strelton.flush(0.5)
    return events


@pytest.fixture()
def captured():
    import strelton
    from strelton.integrations import frameworks_auto

    _django_ready()
    frameworks_auto._DONE.clear()
    frameworks_auto._DISABLED.clear()
    events: list[dict] = []
    strelton.init(
        dsn=_dsn(),
        dry_run=True,
        handler=events.append,
        tracing=False,
        request_events=True,
    )
    try:
        yield events
    finally:
        strelton.close(1.0)


def _view(request, order_id: str):
    from django.http import HttpResponse

    return HttpResponse("ok")


def _fail(request, order_id: str):
    raise ValueError("boom")


globals()["urlpatterns"] = []


def _urls():
    from django.urls import path

    globals()["urlpatterns"] = [
        path("fine/<str:order_id>", _view),
        path("orders/<str:order_id>", _fail),
    ]


def test_success_reports_the_resolver_route(captured: list[dict]) -> None:
    pytest.importorskip("django")
    from django.core.wsgi import get_wsgi_application

    import strelton

    _urls()
    app = get_wsgi_application()
    assert _get(app, "/fine/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert [event["type"] for event in events] == ["request"]
    assert events[0]["route"] == "/fine/<str:order_id>"
    assert events[0]["path"] == "/fine/7"


def _asgi_app():
    from django.core.asgi import get_asgi_application

    return get_asgi_application()


def test_asgi_success_reports_the_resolver_route(captured: list[dict]) -> None:
    pytest.importorskip("django")
    import strelton

    _urls()
    assert _asgi_get(_asgi_app(), "/fine/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert [event["type"] for event in events] == ["request"]
    assert events[0]["route"] == "/fine/<str:order_id>"
    assert events[0]["path"] == "/fine/7"


def test_asgi_failure_reports_the_resolver_route_on_both_events(captured: list[dict]) -> None:
    pytest.importorskip("django")
    import strelton

    _urls()
    _asgi_get(_asgi_app(), "/orders/7")
    events = _settle(captured, 2)
    strelton.flush(1.0)
    routes = {event["type"]: event["route"] for event in events}
    assert routes == {"ValueError": "/orders/<str:order_id>", "request": "/orders/<str:order_id>"}


def test_failure_reports_the_resolver_route_on_both_events(captured: list[dict]) -> None:
    pytest.importorskip("django")
    from django.core.wsgi import get_wsgi_application

    import strelton

    _urls()
    app = get_wsgi_application()
    assert _get(app, "/orders/7") == 500
    events = _settle(captured, 2)
    strelton.flush(1.0)
    routes = {event["type"]: event["route"] for event in events}
    assert routes == {"ValueError": "/orders/<str:order_id>", "request": "/orders/<str:order_id>"}
