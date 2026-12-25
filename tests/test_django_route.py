"""django's WSGI request events report the resolver route, not the URL.

`install_django()` already patched the exception receiver to read `resolver_match`, but the
request event is built by the WSGI middleware before dispatch, so it carried `/orders/7`.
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
