"""Real-framework conformance: a raising route yields exactly one error event,
the response is unchanged, and an expected 404 yields no error event."""

from __future__ import annotations

import asyncio
import io

import pytest


def _dsn() -> str:
    return "https://bra_test_" + "f" * 24 + "@localhost/1"


@pytest.fixture()
def events():
    import strelton
    from strelton.integrations import frameworks_auto

    frameworks_auto._DONE.clear()
    frameworks_auto._DISABLED.clear()
    captured: list[dict] = []
    strelton.init(
        dsn=_dsn(),
        dry_run=True,
        handler=captured.append,
        tracing=False,
        environment="test",
        release="test",
    )
    try:
        yield captured
    finally:
        strelton.close(1.0)


def _errors(events: list[dict]) -> list[dict]:
    return [
        event
        for event in events
        if event.get("event_type") == "exception" or event.get("exception")
    ]




def _assert_error_contract(
    events: list[dict],
    framework: str,
    route: str,
    *,
    method: str = "GET",
    status: int = 500,
) -> None:
    errors = _errors(events)
    assert len(errors) == 1, errors
    event = errors[0]
    assert event["framework"] == framework
    assert event["method"] == method
    assert event["status"] == status
    assert event["route"] == route
    assert event["transaction"] == f"{method} {route}"
    assert event["release"] == "test"
    request = event["request"]
    assert request["method"] == method
    assert request["path"] == event["path"]
    assert request["route"] == route
    assert request["status"] == status
    assert event["tags"]["framework"] == framework

def _wsgi(app, path: str, *, query: str = "", headers: dict | None = None) -> int:
    from wsgiref.util import setup_testing_defaults

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "wsgi.input": io.BytesIO(b""),
    }
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    setup_testing_defaults(environ)
    status = {}

    def start_response(value, headers, exc_info=None):
        status["value"] = value

    try:
        body = b"".join(app(environ, start_response))
    except Exception:
        return 500
    assert body is not None
    return int(status["value"].split()[0])


def _asgi(
    app,
    path: str,
    *,
    method: str = "GET",
    query: str = "",
    headers: dict | None = None,
    json: object = None,
) -> int:
    httpx = pytest.importorskip("httpx")

    async def run() -> int:
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            response = await client.request(
                method, path, params=query, headers=headers, json=json
            )
            return response.status_code

    return asyncio.run(run())


def test_django_native_signal(events):
    _django_ready()
    from django.core.wsgi import get_wsgi_application
    from django.http import Http404
    from django.urls import path

    def boom(request):
        raise RuntimeError("boom")

    def missing(request):
        raise Http404("nope")

    globals()["urlpatterns"] = [path("boom", boom), path("missing", missing)]
    from strelton.integrations.frameworks import django_instrument

    app = django_instrument(get_wsgi_application(), handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "django", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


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
            DATABASES={
                "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
            },
        )
        django.setup()
    settings.DEBUG = False
    settings.ALLOWED_HOSTS = ["*"]
    settings.ROOT_URLCONF = __name__
    try:
        _secret = settings.SECRET_KEY
    except Exception:
        settings.SECRET_KEY = "test"


def test_django_asgi_native_signal(events):
    _django_ready()
    from django.core.asgi import get_asgi_application
    from django.http import Http404
    from django.urls import path

    def boom(request):
        raise RuntimeError("boom")

    def missing(request):
        raise Http404("nope")

    globals()["urlpatterns"] = [path("boom", boom), path("missing", missing)]
    from strelton.integrations.frameworks import django_asgi_instrument

    app = django_asgi_instrument(get_asgi_application(), handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "django", "/boom")
    events.clear()
    assert _asgi(app, "/missing") == 404
    assert _errors(events) == []


def test_flask_native_signal(events):
    pytest.importorskip("flask")
    from flask import Flask, abort

    from strelton.integrations.frameworks import flask_instrument

    app = Flask(__name__)

    @app.route("/boom")
    def boom():
        raise RuntimeError("boom")

    @app.route("/missing")
    def missing():
        abort(404)

    app = flask_instrument(app, handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "flask", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_flask_auto_emits_one_event_per_failure(events):
    pytest.importorskip("flask")
    from flask import Flask

    app = Flask(__name__)

    @app.route("/boom")
    def boom():
        raise RuntimeError("boom")

    assert _wsgi(app, "/boom") == 500
    assert len(events) == 1
    assert events[0]["type"] == "RuntimeError"
    assert events[0]["request"]["url"].endswith("/boom")


def test_request_events_flag_restores_http_telemetry():
    pytest.importorskip("flask")
    import strelton
    from strelton.integrations import frameworks_auto

    frameworks_auto._DONE.clear()
    frameworks_auto._DISABLED.clear()
    captured: list[dict] = []
    strelton.init(
        dsn=_dsn(),
        dry_run=True,
        handler=captured.append,
        tracing=False,
        request_events=True,
    )
    try:
        from flask import Flask

        app = Flask(__name__)

        @app.route("/boom")
        def boom():
            raise RuntimeError("boom")

        assert _wsgi(app, "/boom") == 500
    finally:
        strelton.close(1.0)
    assert [event["type"] for event in captured] == ["RuntimeError", "request"]


def test_fastapi_middleware(events):
    pytest.importorskip("fastapi")
    from fastapi import FastAPI

    from strelton.integrations.frameworks import fastapi_instrument

    app = FastAPI()

    @app.get("/boom")
    def boom():
        raise RuntimeError("boom")

    @app.get("/missing")
    def missing():
        raise RuntimeError("missing")

    app = fastapi_instrument(app, handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "fastapi", "/boom")


def test_starlette_middleware(events):
    pytest.importorskip("starlette")
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    from strelton.integrations.frameworks import starlette_instrument

    async def boom(request):
        raise RuntimeError("boom")

    async def missing(request):
        return PlainTextResponse("nope", status_code=404)

    app = Starlette(routes=[Route("/boom", boom), Route("/missing", missing)])
    app = starlette_instrument(app, handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "starlette", "/boom")
    events.clear()
    assert _asgi(app, "/missing") == 404
    assert _errors(events) == []


def test_bottle_plugin(events):
    bottle = pytest.importorskip("bottle")

    from strelton.integrations.frameworks import bottle_instrument

    app = bottle.Bottle()

    @app.route("/boom")
    def boom():
        raise RuntimeError("boom")

    @app.route("/missing")
    def missing():
        bottle.abort(404, "nope")

    app = bottle_instrument(app, handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "bottle", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_falcon_error_handler(events):
    falcon = pytest.importorskip("falcon")
    from strelton.integrations.frameworks import falcon_instrument

    app = falcon.App() if hasattr(falcon, "App") else falcon.API()

    class Boom:
        def on_get(self, request, response):
            raise RuntimeError("boom")

    class Missing:
        def on_get(self, request, response):
            raise falcon.HTTPNotFound()

    app.add_route("/boom", Boom())
    app.add_route("/missing", Missing())
    app = falcon_instrument(app, handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "falcon", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_quart_signal(events):
    pytest.importorskip("quart")
    from quart import Quart, abort

    from strelton.integrations.frameworks import quart_instrument

    app = Quart("conformance")

    @app.route("/boom")
    async def boom():
        raise RuntimeError("boom")

    @app.route("/missing")
    async def missing():
        abort(404)

    app = quart_instrument(app, handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "quart", "/boom")
    events.clear()
    assert _asgi(app, "/missing") == 404
    assert _errors(events) == []


def test_litestar_after_exception(events):
    pytest.importorskip("litestar")
    from litestar import Litestar, get
    from litestar.exceptions import NotFoundException

    from strelton.integrations.frameworks import litestar_instrument

    @get("/boom")
    async def boom() -> str:
        raise RuntimeError("boom")

    @get("/missing")
    async def missing() -> str:
        raise NotFoundException()

    app = Litestar([boom, missing])
    app = litestar_instrument(app, handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "litestar", "/boom")
    events.clear()
    assert _asgi(app, "/missing") == 404
    assert _errors(events) == []


def test_aiohttp_middleware_skips_expected_http(events):
    pytest.importorskip("aiohttp")
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from strelton.integrations.frameworks import aiohttp_middleware

    async def boom(request):
        raise RuntimeError("boom")

    async def missing(request):
        raise web.HTTPNotFound()

    async def run():
        app = web.Application(
            middlewares=[aiohttp_middleware(handler=events.append, tracing=False)]
        )
        app.router.add_get("/boom", boom)
        app.router.add_get("/missing", missing)
        async with TestClient(TestServer(app)) as client:
            return (await client.get("/boom")).status, (
                await client.get("/missing")
            ).status

    assert asyncio.run(run()) == (500, 404)
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "aiohttp", "/boom")


def test_tornado_native_hook(events):
    pytest.importorskip("tornado")
    import tornado.httpclient
    import tornado.httpserver
    import tornado.web

    from strelton.integrations.frameworks import install_tornado

    class Boom(tornado.web.RequestHandler):
        async def get(self):
            raise RuntimeError("boom")

    class Missing(tornado.web.RequestHandler):
        async def get(self):
            raise tornado.web.HTTPError(404)

    install_tornado()
    app = tornado.web.Application([("/boom", Boom), ("/missing", Missing)])

    async def run():
        server = tornado.httpserver.HTTPServer(app)
        server.listen(0, address="127.0.0.1")
        port = next(iter(server._sockets.values())).getsockname()[1]
        client = tornado.httpclient.AsyncHTTPClient()
        first = await client.fetch(f"http://127.0.0.1:{port}/boom", raise_error=False)
        second = await client.fetch(
            f"http://127.0.0.1:{port}/missing", raise_error=False
        )
        server.stop()
        return first.code, second.code

    assert asyncio.run(run()) == (500, 404)
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "tornado", "/boom")


def test_blacksheep_exception_handler(events):
    pytest.importorskip("blacksheep")
    from blacksheep import Application

    from strelton.integrations.frameworks import blacksheep_instrument

    app = Application()

    @app.router.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    app = blacksheep_instrument(app, handler=events.append, tracing=False)
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "blacksheep", "/boom")
    events.clear()
    assert _asgi(app, "/missing") == 404
    assert _errors(events) == []


def test_sanic_exception_handler(events):
    pytest.importorskip("sanic")
    pytest.importorskip("sanic_testing")
    from sanic import Sanic

    from strelton.integrations.frameworks import sanic_instrument

    app = Sanic("conformance")

    @app.get("/boom")
    async def boom(request):
        raise RuntimeError("boom")

    @app.get("/missing")
    async def missing(request):
        from sanic.exceptions import NotFound

        raise NotFound("nope")

    sanic_instrument(app, handler=events.append, tracing=False)
    _, response = app.test_client.get("/boom")
    assert response.status == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "sanic", "/boom")
    events.clear()
    _, response = app.test_client.get("/missing")
    assert response.status == 404
    assert _errors(events) == []


def test_pyramid_tween(events):
    pytest.importorskip("pyramid")
    from pyramid.config import Configurator

    from strelton.integrations.frameworks import pyramid_instrument

    def boom(request):
        raise RuntimeError("boom")

    config = Configurator()
    config.add_route("boom", "/boom")
    config.add_view(boom, route_name="boom")
    pyramid_instrument(config, handler=events.append, tracing=False)
    app = config.make_wsgi_app()
    assert _wsgi(app, "/boom") == 500
    _assert_error_contract(events, "pyramid", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_cherrypy_tool(events):
    cherrypy = pytest.importorskip("cherrypy")

    from strelton.integrations.frameworks import cherrypy_instrument

    class Root:
        @cherrypy.expose
        def boom(self):
            raise RuntimeError("boom")

    app = cherrypy.Application(Root(), "/", {})
    app = cherrypy_instrument(app, handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    _assert_error_contract(events, "cherrypy", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_hug_exception_handler(events):
    from strelton.integrations import frameworks_auto

    frameworks_auto._DISABLED.add("hug")  # this test covers the explicit instrumentation
    hug = pytest.importorskip("hug")

    from strelton.integrations.frameworks import hug_instrument

    api = hug.API("conformance")
    router = hug.route.API(api)

    @router.get("/boom")
    def boom():
        raise RuntimeError("boom")

    app = hug_instrument(api, handler=events.append, tracing=False)
    assert _wsgi(app, "/boom") == 500
    _assert_error_contract(events, "hug", "/boom")
    events.clear()
    assert _wsgi(app, "/missing") == 404
    assert _errors(events) == []


def test_robyn_exception_handler(events):
    from strelton.integrations import frameworks_auto

    frameworks_auto._DISABLED.add("robyn")  # this test covers the explicit instrumentation
    pytest.importorskip("robyn")
    httpx = pytest.importorskip("httpx")
    import socket
    import threading
    import time

    import robyn

    from strelton.integrations.frameworks import robyn_instrument

    app = robyn.Robyn("robyn_auto_probe")

    @app.get("/boom")
    async def boom(request):
        raise RuntimeError("boom")

    robyn_instrument(app, handler=events.append, tracing=False)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    thread = threading.Thread(
        target=lambda: app.start(host="127.0.0.1", port=port), daemon=True
    )
    thread.start()
    response = None
    for _ in range(50):
        try:
            response = httpx.get(f"http://127.0.0.1:{port}/boom", timeout=2)
            break
        except Exception:
            time.sleep(0.2)
    assert response is not None and response.status_code == 500
    _assert_error_contract(events, "robyn", "/boom")


def test_reflex_api_transformer(events):
    from strelton.integrations import frameworks_auto

    # explicit instrumentation under test, and the inner starlette app must not report too
    frameworks_auto._DISABLED.update({"reflex", "starlette"})
    pytest.importorskip("reflex")
    pytest.importorskip("starlette")
    import reflex
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    from strelton.integrations.frameworks import reflex_instrument

    async def boom(request):
        raise RuntimeError("boom")

    async def missing(request):
        return PlainTextResponse("nope", status_code=404)

    inner = Starlette(routes=[Route("/boom", boom), Route("/missing", missing)])
    app = reflex_instrument(
        reflex.App(), handler=events.append, tracing=False
    )
    asgi = app.api_transformer(inner)
    assert _asgi(asgi, "/boom") == 500
    _assert_error_contract(events, "reflex", "/boom")
    events.clear()
    assert _asgi(asgi, "/missing") == 404
    assert _errors(events) == []


def test_request_context_privacy_and_transaction(events):
    pytest.importorskip("fastapi")
    from fastapi import FastAPI

    import strelton
    from strelton.integrations.frameworks import fastapi_instrument

    app = FastAPI()

    @app.post("/checkout")
    def checkout(payload: dict):
        strelton.set_user({"id": "user-1", "email": "user@example.com"})
        strelton.set_tenant("tenant-9", name="Acme")
        raise RuntimeError("boom")

    app = fastapi_instrument(app, handler=events.append, tracing=False)
    status = _asgi(
        app,
        "/checkout",
        method="POST",
        query="token=secret&page=2",
        headers={
            "authorization": "Bearer secret-token",
            "cookie": "session=secret",
            "user-agent": "conformance-test",
            "x-request-id": "req-123",
        },
        json={"card": "4111111111111111"},
    )
    assert status == 500
    event = _errors(events)[0]
    assert event["transaction"] == "POST /checkout"
    assert event["method"] == "POST"
    request = event["request"]
    assert "secret" not in request["query"]
    assert "page=<redacted>" in request["query"]
    assert request["client_ip"]
    assert request["body"]["length"] > 0
    assert request["body"]["content_type"] == "application/json"
    headers = request["headers"]
    assert headers["user-agent"] == "conformance-test"
    assert headers["x-request-id"] == "req-123"
    assert "authorization" not in headers
    assert "cookie" not in headers
    assert event["user"]["id"] == "user-1"
    assert event["tags"]["tenant_id"] == "tenant-9"
    assert event["contexts"]["tenant"]["name"] == "Acme"


def test_every_event_has_transaction(events):
    import strelton

    try:
        raise RuntimeError("background")
    except RuntimeError as exc:
        strelton.capture_exception(exc)
    strelton.capture_message("hello")
    captured = [
        event
        for event in events
        if event.get("event_type") in {"exception", "message"}
    ]
    assert len(captured) == 2
    assert all(event.get("transaction") for event in captured)


def test_bottle_auto_hook(events):
    bottle = pytest.importorskip("bottle")

    app = bottle.Bottle()

    @app.route("/boom")
    def boom():
        raise RuntimeError("boom")

    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "bottle", "/boom")


def test_falcon_auto_hook(events):
    falcon = pytest.importorskip("falcon")

    app = falcon.App() if hasattr(falcon, "App") else falcon.API()

    class Boom:
        def on_get(self, request, response):
            raise RuntimeError("boom")

    app.add_route("/boom", Boom())
    assert _wsgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "falcon", "/boom")


def test_quart_auto_hook(events):
    pytest.importorskip("quart")
    from quart import Quart

    app = Quart("auto")

    @app.route("/boom")
    async def boom():
        raise RuntimeError("boom")

    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "quart", "/boom")


def test_litestar_auto_hook(events):
    pytest.importorskip("litestar")
    from litestar import Litestar, get

    @get("/boom")
    async def boom() -> str:
        raise RuntimeError("boom")

    app = Litestar([boom])
    assert _asgi(app, "/boom") == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "litestar", "/boom")


def test_aiohttp_auto_hook(events):
    pytest.importorskip("aiohttp")
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    async def boom(request):
        raise RuntimeError("boom")

    async def run():
        app = web.Application()
        app.router.add_get("/boom", boom)
        async with TestClient(TestServer(app)) as client:
            return (await client.get("/boom")).status

    assert asyncio.run(run()) == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "aiohttp", "/boom")


def test_sanic_auto_hook(events):
    pytest.importorskip("sanic")
    pytest.importorskip("sanic_testing")
    from sanic import Sanic

    app = Sanic("auto")

    @app.get("/boom")
    async def boom(request):
        raise RuntimeError("boom")

    _, response = app.test_client.get("/boom")
    assert response.status == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "sanic", "/boom")


def test_tornado_auto_hook(events):
    pytest.importorskip("tornado")
    import tornado.httpclient
    import tornado.httpserver
    import tornado.web

    class Boom(tornado.web.RequestHandler):
        async def get(self):
            raise RuntimeError("boom")

    app = tornado.web.Application([("/boom", Boom)])

    async def run():
        server = tornado.httpserver.HTTPServer(app)
        server.listen(0, address="127.0.0.1")
        port = next(iter(server._sockets.values())).getsockname()[1]
        client = tornado.httpclient.AsyncHTTPClient()
        response = await client.fetch(
            f"http://127.0.0.1:{port}/boom", raise_error=False
        )
        server.stop()
        return response.code

    assert asyncio.run(run()) == 500
    assert len(_errors(events)) == 1
    _assert_error_contract(events, "tornado", "/boom")


def test_hug_auto_instrumentation(events):
    pytest.importorskip("hug")
    import hug

    from strelton.integrations import frameworks_auto

    frameworks_auto._INSTALLERS["hug"]()
    # hug.API is a metaclass singleton, so the patch lands on the metaclass __call__; patching
    # API.__init__ is undone by the rest of hug's own import.
    assert getattr(type(hug.API).__call__, "_strelton_auto", False)
    frameworks_auto._INSTALLERS["hug"]()
    assert getattr(type(hug.API).__call__, "_strelton_auto", False)

    api = hug.API("auto")
    router = hug.route.API(api)

    @router.get("/boom")
    def boom():
        raise RuntimeError("boom")

    assert _wsgi(api.http.server(), "/boom") == 500
    _assert_error_contract(events, "hug", "/boom")


def _run_child(script: str) -> None:
    """Run a scenario in a fresh interpreter.

    robyn.start() spawns a process pool and reflex allows one App per process, so a second
    server in the same pytest process aborts the whole run (observed as "Fatal Python
    error: Aborted" from robyn/processpool.py).
    """
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": "packages:.", "PATH": "/usr/bin:/bin:/usr/local/bin"},
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


_ROBYN_AUTO_SCRIPT = """
import socket, threading, time
import strelton

events = []
strelton.init(
    dsn="https://bra_test_""" + "f" * 24 + """@localhost/1",
    dry_run=True,
    handler=events.append,
    tracing=False,
    environment="test",
    release="test",
)
import robyn
from strelton.integrations import frameworks_auto

assert getattr(robyn.Robyn.start, "_strelton_auto", False), "robyn not auto-instrumented"
app = robyn.Robyn("robyn_auto_probe")

@app.get("/boom")
async def boom(request):
    raise RuntimeError("boom")

sock = socket.socket()
sock.bind(("127.0.0.1", 0))
port = sock.getsockname()[1]
sock.close()
threading.Thread(target=lambda: app.start(host="127.0.0.1", port=port), daemon=True).start()
import httpx

response = None
for _ in range(50):
    try:
        response = httpx.get("http://127.0.0.1:%d/boom" % port, timeout=2)
        break
    except Exception:
        time.sleep(0.2)
assert response is not None and response.status_code == 500, response
errors = [e for e in events if e.get("framework") == "robyn"]
assert len(errors) == 1, errors
event = errors[0]
assert event["method"] == "GET" and event["status"] == 500, event
assert event["route"] == "/boom" and event["transaction"] == "GET /boom", event
assert event["request"]["path"] == "/boom", event
print("OK")
"""

_REFLEX_AUTO_SCRIPT = """
import asyncio
import strelton

events = []
strelton.init(
    dsn="https://bra_test_""" + "f" * 24 + """@localhost/1",
    dry_run=True,
    handler=events.append,
    tracing=False,
    environment="test",
    release="test",
)
import reflex
from strelton.integrations import frameworks_auto

assert getattr(reflex.app.App.__init__, "_strelton_auto", False), "reflex not auto-instrumented"
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

async def boom(request):
    raise RuntimeError("boom")

async def missing(request):
    return PlainTextResponse("nope", status_code=404)

inner = Starlette(routes=[Route("/boom", boom), Route("/missing", missing)])
asgi = reflex.App().api_transformer(inner)

scope = {"type": "http", "method": "GET", "path": "/boom", "raw_path": b"/boom",
         "query_string": b"", "headers": [], "scheme": "http", "server": ("test", 80),
         "client": ("127.0.0.1", 1), "http_version": "1.1"}

async def call(scope):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    try:
        await asgi(scope, receive, send)
    except RuntimeError:
        messages.append({"type": "http.response.start", "status": 500, "headers": []})
    return messages

messages = asyncio.run(call(dict(scope)))
status = [m for m in messages if m["type"] == "http.response.start"][0]["status"]
assert status == 500, status
errors = [e for e in events if e.get("framework") == "reflex"]
assert len(errors) == 1, errors
event = errors[0]
assert event["route"] == "/boom" and event["transaction"] == "GET /boom", event
assert event["request"]["path"] == "/boom", event
print("OK")
"""


def test_robyn_auto_instrumentation():
    pytest.importorskip("robyn")
    pytest.importorskip("httpx")
    _run_child(_ROBYN_AUTO_SCRIPT)


def test_reflex_auto_instrumentation():
    pytest.importorskip("reflex")
    pytest.importorskip("starlette")
    _run_child(_REFLEX_AUTO_SCRIPT)
