"""tornado, aiohttp and sanic name the rule on the request event too.

The last three H2b rows. aiohttp and sanic emitted a request event with no route (the
middleware computed the rule and never stored it), and tornado emitted nothing at all
because the auto path only installed the error hook - `tornado_middleware` existed but
nothing wrapped `RequestHandler._execute`.
"""

from __future__ import annotations

import asyncio
import time
import urllib.error
import urllib.request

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


def _request_routes(events: list[dict]) -> list[str]:
    return [event.get("route") or "" for event in events if event.get("type") == "request"]


def _aiohttp_get(path: str) -> int:
    import aiohttp
    from aiohttp import web

    async def handler(request) -> object:
        return web.Response(text="ok")

    async def drive() -> int:
        app = web.Application()
        app.router.add_get("/orders/{order_id}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.get(f"http://127.0.0.1:{port}{path}") as response,
            ):
                return int(response.status)
        finally:
            await runner.cleanup()

    return asyncio.run(drive())


def _tornado_get(path: str, decorate: bool = False) -> int:
    import tornado.web

    from strelton.integrations.frameworks import tornado_middleware

    class Orders(tornado.web.RequestHandler):
        @tornado_middleware if decorate else (lambda function: function)
        async def get(self, order_id: str) -> None:
            self.write("ok")

    def fetch(port: int) -> int:
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
                return int(response.status)
        except urllib.error.HTTPError as exc:
            exc.read()
            return int(exc.code)

    async def drive() -> int:
        app = tornado.web.Application([(r"/orders/([^/]+)", Orders)])
        server = app.listen(0, address="127.0.0.1")
        sockets = getattr(server, "_sockets", {}) or {}
        port = next(iter(sockets.values())).getsockname()[1]
        try:
            return await asyncio.to_thread(fetch, port)
        finally:
            server.stop()

    return asyncio.run(drive())


def _tornado_get_decorated(path: str) -> int:
    return _tornado_get(path, decorate=True)


def _sanic_get(path: str) -> int:
    from sanic import Sanic, text
    from sanic_testing.testing import SanicTestClient

    app = Sanic("strelton_request_events_test")

    @app.get("/orders/<order_id:str>")
    def order(request, order_id: str) -> object:
        return text("ok")

    _, response = SanicTestClient(app).get(path)
    return int(response.status)


@pytest.mark.parametrize(
    ("module", "call", "route"),
    [
        ("tornado", _tornado_get, "/orders/{arg}"),
        ("tornado", _tornado_get_decorated, "/orders/{arg}"),
        ("aiohttp", _aiohttp_get, "/orders/{order_id}"),
        ("sanic", _sanic_get, "/orders/<order_id:str>"),
    ],
)
def test_success_reports_the_rule(
    captured: list[dict], module: str, call, route: str
) -> None:
    pytest.importorskip(module)
    import strelton

    assert call("/orders/7") == 200
    events = _settle(captured, 1)
    strelton.flush(1.0)
    assert _request_routes(events) == [route]
