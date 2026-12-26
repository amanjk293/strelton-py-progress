"""quart, litestar and blacksheep get request events from the ASGI callable.

All three installed an error hook and never wrapped `__call__`, so a successful request
produced no event. The wrapper is the ASGI twin of the bottle/pyramid/falcon one; each
framework then stamps the matched rule into the scope: quart from its `before_request`
hook, blacksheep by matching the path against its router (`_blacksheep_route`), litestar
through the `route_handler` the middleware already falls back to.
"""

from __future__ import annotations

import asyncio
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


def _asgi_get(app, path: str) -> int:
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


def _quart_app():
    from quart import Quart

    app = Quart(__name__)

    @app.get("/orders/<order_id>")
    async def order(order_id: str) -> str:
        return "ok"

    return app


def _litestar_app():
    from litestar import Litestar, get

    @get("/orders/{order_id:str}", sync_to_thread=False)
    def order(order_id: str) -> str:
        return "ok"

    return Litestar([order])


def _blacksheep_app():
    from blacksheep import Application, text

    app = Application()

    @app.router.get("/req-events/{order_id}")
    def order(order_id: str):
        return text("ok")

    return app


@pytest.mark.parametrize(
    ("module", "builder", "path", "route"),
    [
        ("quart", _quart_app, "/orders/7", "/orders/<order_id>"),
        ("litestar", _litestar_app, "/orders/7", "/orders/{order_id}"),
        ("blacksheep", _blacksheep_app, "/req-events/7", "/req-events/{order_id}"),
    ],
)
def test_asgi_success_reports_the_rule(
    captured: list[dict], module: str, builder, path: str, route: str
) -> None:
    pytest.importorskip(module)
    import strelton

    assert _asgi_get(builder(), path) == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _routes(events) == {"request": [route]}
    assert events[0]["path"] == path
