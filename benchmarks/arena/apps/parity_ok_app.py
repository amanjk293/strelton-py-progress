from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any, Callable

from benchmarks.arena.apps.parity_app import (
    CLIENT_HEADERS,
    PATH,
    QUERY,
    _drive,
    _wsgi_call,
)


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write("ARENA " + json.dumps(payload) + "\n")
    sys.stdout.flush()


def _flask() -> Any:
    from flask import Flask

    app = Flask("parity-ok")

    @app.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        return "ok"

    return app.test_client().get(f"{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS)


def _flask_blueprint() -> Any:
    from flask import Blueprint, Flask

    app = Flask("parity-ok")
    blueprint = Blueprint("v1", __name__, url_prefix="/api/v1")

    @blueprint.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        return "ok"

    app.register_blueprint(blueprint)
    return app.test_client().get(
        f"/api/v1{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS
    )


def _starlette() -> Any:
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    async def order(request: Any) -> Any:
        return PlainTextResponse("ok")

    return Starlette(routes=[Route("/orders/{order_id}", order)])


def _fastapi() -> Any:
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/orders/{order_id}")
    def order(order_id: str) -> dict[str, bool]:
        return {"ok": True}

    return app


def _blacksheep() -> Any:
    from blacksheep import Application, text
    from blacksheep.testing import TestClient

    async def drive() -> dict[str, Any]:
        app = Application()

        @app.router.get("/orders/{order_id}")
        def order(order_id: str) -> Any:
            return text("ok")

        await app.start()
        try:
            response = await TestClient(app).get(
                f"{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS
            )
            body = getattr(response.content, "data", b"") or b""
            return {"status": response.status, "bytes": len(body)}
        finally:
            await app.stop()

    return asyncio.run(drive())


def _sanic() -> Any:
    from sanic import Sanic, text
    from sanic_testing.testing import SanicTestClient

    app = Sanic("parity_ok_probe")

    @app.get("/orders/<order_id:str>")
    def order(request: Any, order_id: str) -> Any:
        return text("ok")

    client = SanicTestClient(app)
    _, body = client.get(f"{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS)
    return {"status": body.status, "bytes": len(body.content or b"")}


def _quart() -> Any:
    from quart import Quart

    app = Quart(__name__)

    @app.get("/orders/<order_id>")
    async def order(order_id: str) -> str:
        return "ok"

    return app


def _litestar() -> Any:
    from litestar import Litestar, get

    @get("/orders/{order_id:str}")
    def order(order_id: str) -> str:
        return "ok"

    return Litestar([order])


def _bottle() -> Any:
    import bottle

    app = bottle.Bottle()

    @app.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        return "ok"

    return _wsgi_call(app)


def _cherrypy() -> Any:
    import cherrypy

    class Orders:
        @cherrypy.expose
        def default(self, order_id: str = "", **_: Any) -> str:
            return "ok"

    cherrypy.tree.mount(Orders(), "/orders")
    return _wsgi_call(cherrypy.tree)


def _falcon() -> Any:
    import falcon

    class Orders:
        def on_get(self, request: Any, response: Any, order_id: str) -> None:
            response.text = "ok"

    app = falcon.App()
    app.add_route("/orders/{order_id}", Orders())
    return _wsgi_call(app)


def _pyramid() -> Any:
    from pyramid.config import Configurator

    def order(request: Any) -> str:
        return "ok"

    with Configurator() as config:
        config.add_route("order", "/orders/{order_id}")
        config.add_view(order, route_name="order", renderer="string")
        return _wsgi_call(config.make_wsgi_app())


def _aiohttp() -> Any:
    import aiohttp
    from aiohttp import web

    async def handler(request: Any) -> Any:
        return web.Response(text="ok")

    async def drive() -> dict[str, Any]:
        app = web.Application()
        app.router.add_get("/orders/{order_id}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        captured: dict[str, Any] = {}
        try:
            async with aiohttp.ClientSession() as session, session.get(
                f"http://127.0.0.1:{port}{PATH}?{QUERY.decode()}",
                headers=CLIENT_HEADERS,
            ) as response:
                captured["status"] = response.status
                captured["bytes"] = len(await response.read())
        finally:
            await runner.cleanup()
        return captured

    return asyncio.run(drive())


def _tornado() -> Any:
    import urllib.error
    import urllib.request

    import tornado.web

    class Orders(tornado.web.RequestHandler):
        def get(self, order_id: str) -> None:
            self.write("ok")

    def fetch(port: int) -> dict[str, Any]:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}{PATH}?{QUERY.decode()}",
            headers=CLIENT_HEADERS,
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return {"status": response.status, "bytes": len(response.read())}
        except urllib.error.HTTPError as exc:
            return {"status": exc.code, "bytes": len(exc.read())}

    async def drive() -> dict[str, Any]:
        app = tornado.web.Application([(r"/orders/([^/]+)", Orders)])
        server = app.listen(0, address="127.0.0.1")
        sockets = getattr(server, "_sockets", {}) or {}
        port = next(iter(sockets.values())).getsockname()[1]
        try:
            return await asyncio.to_thread(fetch, port)
        finally:
            server.stop()

    return asyncio.run(drive())


urlpatterns: list[Any] = []


def _django_view(request: Any, order_id: str) -> Any:
    from django.http import HttpResponse

    return HttpResponse("ok")


def _django_setup() -> None:
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            SECRET_KEY="arena-parity-ok",
            ALLOWED_HOSTS=["*"],
            ROOT_URLCONF=__name__,
            MIDDLEWARE=[],
            DATABASES={},
            INSTALLED_APPS=[],
        )
    import django
    from django.urls import path

    urlpatterns.append(path("orders/<str:order_id>", _django_view))
    django.setup()


def _django() -> Any:
    _django_setup()
    from django.core.wsgi import get_wsgi_application

    return _wsgi_call(get_wsgi_application())


def _django_asgi() -> Any:
    _django_setup()
    from django.core.asgi import get_asgi_application

    return _drive(get_asgi_application())


def _django_ninja() -> Any:
    _django_setup()
    from django.core.wsgi import get_wsgi_application
    from django.urls import path
    from ninja import NinjaAPI

    api = NinjaAPI()

    @api.get("/orders/{order_id}")
    def order(request: Any, order_id: str) -> dict[str, bool]:
        return {"ok": True}

    urlpatterns.append(path("", api.urls))
    return _wsgi_call(get_wsgi_application())


RUNNERS: dict[str, Callable[[], Any]] = {
    "flask": _flask,
    "flask-blueprint": _flask_blueprint,
    "starlette": lambda: _drive(_starlette()),
    "fastapi": lambda: _drive(_fastapi()),
    "django": _django,
    "django-asgi": _django_asgi,
    "django-ninja": _django_ninja,
    "bottle": _bottle,
    "cherrypy": _cherrypy,
    "falcon": _falcon,
    "pyramid": _pyramid,
    "aiohttp": _aiohttp,
    "tornado": _tornado,
    "blacksheep": _blacksheep,
    "sanic": _sanic,
    "quart": lambda: _drive(_quart()),
    "litestar": lambda: _drive(_litestar()),
}


def main(argv: list[str]) -> int:
    framework = os.environ.get("ARENA_FRAMEWORK", "flask")
    runner = RUNNERS.get(framework)
    if runner is None:
        _emit({"framework": framework, "error": "no runner", "completed": 0})
        return 2
    import strelton

    collected: list[dict[str, Any]] = []
    strelton.init(
        dsn=os.environ["ARENA_DSN"],
        release="arena@1.0.0",
        environment="arena",
        send_default_pii=False,
        handler=collected.append,
        request_events=True,
    )
    response = runner()
    strelton.flush(timeout=10.0)
    status = getattr(response, "status_code", None)
    if status is None and isinstance(response, dict):
        status = response.get("status")
    _emit(
        {
            "framework": framework,
            "status": status,
            "completed": 1,
            "events": [
                {
                    key: event.get(key)
                    for key in ("type", "route", "path", "status", "transaction", "framework")
                }
                for event in collected
            ],
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
