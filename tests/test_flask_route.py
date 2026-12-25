"""Flask request events report the matched rule, not the concrete path.

A blueprint route must report the full prefixed template (`/api/v1/orders/<int:order_id>`);
the URL id must never reach the event, because that is what turns one endpoint into one
grouping key per customer record.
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


def _app():
    from flask import Blueprint, Flask

    blueprint = Blueprint("orders", __name__, url_prefix="/api/v1")

    @blueprint.get("/orders/<int:order_id>")
    def order(order_id: int) -> str:
        return "ok"

    @blueprint.get("/boom/<int:order_id>")
    def boom(order_id: int) -> str:
        raise ValueError("boom")

    app = Flask("routes")
    app.register_blueprint(blueprint)
    return app


def _get(app, path: str) -> int:
    from werkzeug.test import Client

    response = Client(app).get(path)
    return response.status_code


def _routes(events: list[dict]) -> dict[str, list[str]]:
    routes: dict[str, list[str]] = {}
    for event in events:
        kind = event.get("type", "")
        route = event.get("route")
        if kind == "request":
            route = (event.get("request") or {}).get("route") or route
        routes.setdefault(kind, []).append(route or "")
    return routes


def test_blueprint_success_reports_the_rule(captured: list[dict]) -> None:
    pytest.importorskip("flask")
    import strelton

    assert _get(_app(), "/api/v1/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events)["request"] == ["/api/v1/orders/<int:order_id>"]


def test_blueprint_failure_reports_the_rule_on_both_events(captured: list[dict]) -> None:
    pytest.importorskip("flask")
    import strelton

    assert _get(_app(), "/api/v1/boom/7") == 500
    events = _settle(captured, 2)
    strelton.flush(1.0)
    routes = _routes(events)
    assert routes["ValueError"] == ["/api/v1/boom/<int:order_id>"]
    assert routes["request"] == ["/api/v1/boom/<int:order_id>"]


def test_unmatched_path_stays_a_path_and_reports_no_error(captured: list[dict]) -> None:
    pytest.importorskip("flask")
    import strelton

    assert _get(_app(), "/api/v1/orders/7/missing") == 404
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": ["/api/v1/orders/7/missing"]}


def test_route_reaches_the_transaction_name(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("flask")
    import strelton
    from strelton.integrations import frameworks_auto

    frameworks_auto._DONE.clear()
    frameworks_auto._DISABLED.clear()
    from strelton.integrations import web

    spans: list[object] = []
    original = web.start_transaction

    def _start(name: str, **kwargs: object) -> object:
        span = original(name, **kwargs)
        spans.append(span)
        return span

    monkeypatch.setattr(web, "start_transaction", _start)
    strelton.init(
        dsn=_dsn(), dry_run=True, handler=lambda event: None, request_events=True, tracing=True
    )
    try:
        assert _get(_app(), "/api/v1/orders/7") == 200
    finally:
        strelton.close(1.0)
    assert [span.name for span in spans] == ["GET /api/v1/orders/<int:order_id>"]
