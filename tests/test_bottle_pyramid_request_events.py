"""bottle and pyramid get request events from the auto path, with the route template.

Both install a plugin/tween for the error route but no WSGI middleware, so a successful
request produced no event at all and there was nothing to name the transaction. The auto
installer wraps `Bottle.wsgi` and `Configurator.make_wsgi_app` the way it already wrapped
`Flask.wsgi_app`.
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
        kind = event.get("type", "")
        route = event.get("route")
        routes.setdefault(kind, []).append(route or "")
    return routes


def _bottle_app():
    import bottle

    app = bottle.Bottle()

    @app.get("/orders/<order_id:int>")
    def order(order_id: int) -> str:
        return "ok"

    @app.get("/boom/<order_id:int>")
    def boom(order_id: int) -> str:
        raise ValueError("boom")

    return app


def _pyramid_app():
    from pyramid.config import Configurator
    from pyramid.response import Response

    def order(request) -> object:
        return Response("ok")

    def boom(request) -> object:
        raise ValueError("boom")

    config = Configurator()
    config.add_route("order", "/orders/{order_id}")
    config.add_view(order, route_name="order")
    config.add_route("boom", "/boom/{order_id}")
    config.add_view(boom, route_name="boom")
    return config.make_wsgi_app()


def _get(app, path: str) -> int:
    from werkzeug.test import Client

    try:
        return Client(app).get(path).status_code
    except ValueError:
        return 500


def test_bottle_success_reports_the_rule(captured: list[dict]) -> None:
    pytest.importorskip("bottle")
    import strelton

    assert _get(_bottle_app(), "/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": ["/orders/<order_id:int>"]}


def test_bottle_failure_reports_the_rule_on_both_events(captured: list[dict]) -> None:
    pytest.importorskip("bottle")
    import strelton

    assert _get(_bottle_app(), "/boom/7") == 500
    events = _settle(captured, 2)
    strelton.flush(1.0)
    routes = _routes(events)
    assert routes["ValueError"] == ["/boom/<order_id:int>"]
    assert routes["request"] == ["/boom/<order_id:int>"]


def test_pyramid_success_reports_the_rule(captured: list[dict]) -> None:
    pytest.importorskip("pyramid")
    import strelton

    assert _get(_pyramid_app(), "/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": ["/orders/{order_id}"]}


def test_pyramid_failure_reports_the_rule_on_both_events(captured: list[dict]) -> None:
    pytest.importorskip("pyramid")
    import strelton

    assert _get(_pyramid_app(), "/boom/7") == 500
    events = _settle(captured, 2)
    strelton.flush(1.0)
    routes = _routes(events)
    assert routes["ValueError"] == ["/boom/{order_id}"]
    assert routes["request"] == ["/boom/{order_id}"]
