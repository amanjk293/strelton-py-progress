"""falcon and cherrypy get request events from their WSGI callable, with the rule.

Both reported the error route without ever producing a request event, for the same reason
bottle and pyramid did not: the auto path installed an error hook but nothing wrapped the
callable the server invokes. falcon stamps `request.uri_template` from a middleware
component; cherrypy computes the rule from the handler it dispatched to, and writes it
through a context variable because it hands the view a copy of the environ.
"""

from __future__ import annotations

import time

import pytest


def _dsn() -> str:
    return "https://bra_test_" + "f" * 24 + "@localhost/1"


@pytest.fixture()
def captured():
    import strelton
    from strelton.integrations import frameworks_auto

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


def _settle(events: list[dict], count: int) -> list[dict]:
    import strelton

    deadline = time.time() + 10.0
    while time.time() < deadline and len(events) < count:
        strelton.flush(0.5)
    return events


def _routes(events: list[dict]) -> dict[str, list[str]]:
    routes: dict[str, list[str]] = {}
    for event in events:
        routes.setdefault(event.get("type", ""), []).append(event.get("route") or "")
    return routes


def _get(app, path: str) -> int:
    from werkzeug.test import Client

    try:
        return Client(app).get(path).status_code
    except ValueError:
        return 500


def _falcon_app():
    import falcon

    class Orders:
        def on_get(self, request, response, order_id: str) -> None:
            response.text = "ok"

    app = falcon.App()
    app.add_route("/orders/{order_id}", Orders())
    return app


def _cherrypy_app():
    import cherrypy

    class Orders:
        @cherrypy.expose
        def default(self, order_id: str = "", **_):
            return "ok"

    cherrypy.tree.mount(Orders(), "/orders")
    return cherrypy.tree


def test_falcon_success_reports_the_rule(captured: list[dict]) -> None:
    pytest.importorskip("falcon")
    import strelton

    assert _get(_falcon_app(), "/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": ["/orders/{order_id}"]}


def test_cherrypy_success_reports_the_rule(captured: list[dict]) -> None:
    pytest.importorskip("cherrypy")
    import strelton

    assert _get(_cherrypy_app(), "/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": ["/orders/{order_id}"]}
    assert events[0]["path"] == "/orders/7"
