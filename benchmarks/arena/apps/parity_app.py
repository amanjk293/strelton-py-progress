"""Request-context parity probe for strelton across the frameworks it auto-instruments.

Django is driven twice, once through get_wsgi_application() and once through
get_asgi_application(), because the two deployment paths are instrumented separately.

Needs flask, starlette, fastapi and django in the running interpreter. bottle,
cherrypy, falcon, pyramid, aiohttp and tornado are covered when installed (the
runner reports anything missing as "not installed"). The native-server probes
drive a real socket on 127.0.0.1.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
from typing import Any, Callable

PLANT = "ValueError"
PATH = "/orders/48213"
# the token travels in the query string and in a header that is not allow-listed, so the
# harness can prove neither one reaches the wire in clear
SECRET = "parity-secret-9f3a"
QUERY = f"expand=items&currency=EUR&token={SECRET}".encode()
HEADERS = [
    (b"host", b"parity.local"),
    (b"x-request-id", b"req-77"),
    (b"x-api-key", SECRET.encode()),
]
CLIENT_HEADERS = {"X-Request-Id": "req-77", "X-Api-Key": SECRET}


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write("ARENA " + json.dumps(payload) + "\n")
    sys.stdout.flush()


def _fail() -> None:
    raise ValueError("parity probe")


def _flask() -> Any:
    from flask import Flask

    app = Flask("parity")

    @app.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        _fail()
        return "unreachable"

    return app.test_client().get(
        f"{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS
    )


def _starlette() -> Any:
    from starlette.applications import Starlette
    from starlette.routing import Route

    async def order(request: Any) -> Any:
        _fail()

    return Starlette(routes=[Route("/orders/{order_id}", order)])


def _fastapi() -> Any:
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/orders/{order_id}")
    async def order(order_id: str) -> None:
        _fail()

    return app


def _blacksheep() -> Any:
    import asyncio

    from blacksheep import Application
    from blacksheep.testing import TestClient

    async def drive() -> dict[str, Any]:
        app = Application()

        @app.router.get("/orders/{order_id}")
        async def order(order_id: str) -> None:
            _fail()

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
    from sanic import Sanic
    from sanic_testing.testing import SanicTestClient

    app = Sanic("parity_probe")

    @app.get("/orders/<order_id:str>")
    async def order(request: Any, order_id: str) -> Any:
        _fail()

    client = SanicTestClient(app)
    _, body = client.get(f"{PATH}?{QUERY.decode()}", headers=CLIENT_HEADERS)
    return {"status": body.status, "bytes": len(body.content or b"")}


def _quart() -> Any:
    from quart import Quart

    app = Quart(__name__)

    @app.get("/orders/<order_id>")
    async def order(order_id: str) -> None:
        _fail()

    return app


def _litestar() -> Any:
    from litestar import Litestar, get

    @get("/orders/{order_id:str}")
    async def order(order_id: str) -> None:
        _fail()

    return Litestar([order])


def _drive(app: Any) -> Any:
    async def run() -> dict[str, Any]:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": PATH,
            "raw_path": PATH.encode(),
            "query_string": QUERY,
            "root_path": "",
            "headers": HEADERS,
            "client": ("127.0.0.1", 5555),
            "server": ("parity.local", 80),
        }
        sent: dict[str, Any] = {}
        body_sent = False

        async def receive() -> dict[str, Any]:
            # Django's ASGI handler asserts on a second `http.request` after the body, so the
            # stream has to end the way a real server ends it.
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            # A disconnect before the response is queued makes Django drop the response, which
            # is what a real client does not do.
            await asyncio.sleep(0.05)
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            sent.setdefault("status", message.get("status"))

        try:
            await app(scope, receive, send)
        except BaseException as exc:
            sent["raised"] = type(exc).__name__
        return sent

    return asyncio.run(run())


def _wsgi_call(application: Any) -> dict[str, Any]:
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": PATH,
        "QUERY_STRING": QUERY.decode(),
        "SERVER_NAME": "parity.local",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": sys.stderr,
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "HTTP_HOST": "parity.local",
        "HTTP_X_REQUEST_ID": "req-77",
    }
    captured: dict[str, Any] = {}

    def start_response(status: str, headers: list[Any], exc_info: Any = None) -> Any:
        captured["status"] = int(status.split(" ", 1)[0])
        return lambda chunk: None

    try:
        body = list(application(environ, start_response))
    except BaseException as exc:
        captured["raised"] = type(exc).__name__
        body = []
    captured["bytes"] = sum(len(chunk) for chunk in body)
    return captured


def _bottle() -> Any:
    import bottle

    app = bottle.Bottle()

    @app.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        _fail()
        return "unreachable"

    return _wsgi_call(app)


def _cherrypy() -> Any:
    import cherrypy

    class Orders:
        @cherrypy.expose
        def default(self, order_id: str = "", **_: Any) -> str:
            _fail()
            return "unreachable"

    cherrypy.tree.mount(Orders(), "/orders")
    return _wsgi_call(cherrypy.tree)


def _falcon() -> Any:
    import falcon

    class Orders:
        def on_get(self, request: Any, response: Any, order_id: str) -> None:
            _fail()

    app = falcon.App()
    app.add_route("/orders/{order_id}", Orders())
    return _wsgi_call(app)


def _pyramid() -> Any:
    from pyramid.config import Configurator

    def order(request: Any) -> Any:
        _fail()

    with Configurator() as config:
        config.add_route("order", "/orders/{order_id}")
        config.add_view(order, route_name="order", renderer="string")
        return _wsgi_call(config.make_wsgi_app())


def _aiohttp() -> Any:
    import aiohttp
    from aiohttp import web

    async def handler(request: Any) -> Any:
        _fail()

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
            async with aiohttp.ClientSession() as session:
                async with session.get(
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
    import asyncio
    import urllib.error
    import urllib.request

    import tornado.web

    class Orders(tornado.web.RequestHandler):
        def get(self, order_id: str) -> None:
            _fail()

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


def _django_setup() -> None:
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            SECRET_KEY="arena-parity",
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
    """Drive the real deployment path: get_wsgi_application() behind a WSGI call."""
    _django_setup()
    from django.core.wsgi import get_wsgi_application

    return _wsgi_call(get_wsgi_application())


def _django_asgi() -> Any:
    """The same view behind get_asgi_application(), the Django 4+ deployment path."""
    _django_setup()
    from django.core.asgi import get_asgi_application

    return _drive(get_asgi_application())


urlpatterns: list[Any] = []


def _django_view(request: Any, order_id: str) -> Any:
    _fail()


RUNNERS: dict[str, Callable[[], Any]] = {
    "flask": _flask,
    "fastapi": lambda: _drive(_fastapi()),
    "starlette": lambda: _drive(_starlette()),
    "django": _django,
    "django-asgi": _django_asgi,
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

    strelton.init(
        dsn=os.environ["ARENA_DSN"],
        release="arena@1.0.0",
        environment="arena",
        send_default_pii=False,
    )
    response = runner()
    strelton.flush(timeout=10.0)
    status = getattr(response, "status_code", None)
    if status is None and isinstance(response, dict):
        status = response.get("status")
    _emit({"framework": framework, "status": status, "completed": 1})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
