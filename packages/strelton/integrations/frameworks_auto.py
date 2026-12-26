from __future__ import annotations

import contextlib
import functools
import logging
import sys
import threading
import weakref
from typing import Any, Optional

from strelton.core.import_hook import register_import_callback

_LOGGER = logging.getLogger("strelton.frameworks_auto")
_LOCK = threading.Lock()
_DONE: set[str] = set()
_FAILED: dict[str, str] = {}
_DISABLED: set[str] = set()
_HANDLER: Optional[Any] = None
_TRACING: Optional[bool] = None
_AUTO_MIDDLEWARE: weakref.WeakKeyDictionary[Any, dict[str, Any]] = (
    weakref.WeakKeyDictionary()
)


def install_framework_auto(
    *,
    handler: Optional[Any] = None,
    tracing: Optional[bool] = None,
    disabled: Any = (),
    enabled: bool = True,
) -> None:
    global _HANDLER, _TRACING, _DISABLED
    if not enabled:
        return
    _HANDLER = handler
    _TRACING = tracing
    _DISABLED = {str(name).lower() for name in (disabled or ())}
    register_import_callback(_on_import)
    for name in (
        "django",
        "flask",
        "fastapi",
        "starlette",
        "bottle",
        "falcon",
        "quart",
        "litestar",
        "aiohttp",
        "tornado",
        "sanic",
        "celery",
        "sqlalchemy",
        "blacksheep",
        "pyramid",
        "cherrypy",
        "hug",
        "robyn",
        "reflex",
        "ninja",
    ):
        if name in sys.modules:
            _on_import(name)


def _on_import(name: str) -> None:
    parts = name.split(".", 1)
    root = parts[0].lower()
    if len(parts) > 1:
        return
    if root in _DISABLED or root in _DONE:
        return
    installer = _INSTALLERS.get(root)
    if installer is None:
        return
    with _LOCK:
        if root in _DONE:
            return
        _DONE.add(root)
    try:
        installer()
    except Exception as exc:
        with _LOCK:
            _DONE.discard(root)
        _note_failure(root, exc)
    else:
        with _LOCK:
            _FAILED.pop(root, None)


def _note_failure(root: str, exc: BaseException) -> None:
    detail = f"{type(exc).__name__}: {exc}"
    with _LOCK:
        _FAILED[root] = detail
    _LOGGER.debug("auto-instrumentation for %s failed: %s", root, detail)
    with contextlib.suppress(Exception):
        from .registry import mark_integration

        mark_integration(root, "FAILED", detail)


def failed_installers() -> dict[str, str]:
    with _LOCK:
        return dict(_FAILED)


def _install_django() -> None:
    import django.core.asgi as django_asgi
    import django.core.wsgi as django_wsgi

    from .frameworks import ASGIMiddleware, WSGIMiddleware, install_django

    def _wrap(factory: Any, middleware: Any, framework: str) -> Any:
        if getattr(factory, "_strelton_auto", False):
            return factory

        def _factory(*args: Any, **kwargs: Any) -> Any:
            install_django()
            return middleware(
                factory(*args, **kwargs),
                handler=_HANDLER,
                framework=framework,
                tracing=_TRACING,
                auto=True,
            )

        _factory._strelton_auto = True
        return _factory

    install_django()
    django_wsgi.get_wsgi_application = _wrap(
        django_wsgi.get_wsgi_application, WSGIMiddleware, "django"
    )
    django_asgi.get_asgi_application = _wrap(
        django_asgi.get_asgi_application, ASGIMiddleware, "django"
    )


def _install_ninja() -> None:
    from .frameworks import install_django_ninja

    install_django_ninja()


def _install_flask() -> None:
    from flask import Flask

    from .frameworks import WSGIMiddleware, install_flask

    original = Flask.wsgi_app
    if getattr(original, "_strelton_auto", False):
        return

    def wsgi_app(self: Any, environ: Any, start_response: Any) -> Any:
        if getattr(self, "_strelton_skip_auto", False):
            return original(self, environ, start_response)
        middleware = getattr(self, "_strelton_auto_middleware", None)
        if middleware is None:
            install_flask(self)
            middleware = WSGIMiddleware(
                original.__get__(self, type(self)),
                handler=_HANDLER,
                framework="flask",
                tracing=_TRACING,
                auto=True,
            )
            self._strelton_auto_middleware = middleware
        return middleware(environ, start_response)

    wsgi_app._strelton_auto = True
    Flask.wsgi_app = wsgi_app


def _patch_build_stack(cls: Any, framework: str) -> None:
    from .frameworks import ASGIMiddleware

    original = cls.build_middleware_stack
    if getattr(original, "_strelton_auto", False):
        return

    def build_middleware_stack(self: Any) -> Any:
        if getattr(self, "_strelton_skip_auto", False):
            return original(self)
        return ASGIMiddleware(
            original(self),
            handler=_HANDLER,
            framework=framework,
            tracing=_TRACING,
            auto=True,
        )

    build_middleware_stack._strelton_auto = True
    cls.build_middleware_stack = build_middleware_stack


def _install_starlette() -> None:
    from starlette.applications import Starlette

    _patch_build_stack(Starlette, "starlette")


def _install_fastapi() -> None:
    import fastapi

    if not hasattr(fastapi, "FastAPI"):
        raise RuntimeError("fastapi is not ready")
    _patch_build_stack(fastapi.FastAPI, "fastapi")


def _install_celery() -> None:
    from .celery_integration import install_celery

    install_celery(handler=_HANDLER, tracing=_TRACING)


def _install_sqlalchemy() -> None:
    from .db import install_sqlalchemy

    install_sqlalchemy()


_INSTALLING = threading.local()


def _begin_install() -> bool:
    if getattr(_INSTALLING, "depth", 0):
        return False
    _INSTALLING.depth = 1
    return True


def _cached_middleware(owner: Any, key: str, build: Any) -> Any:
    with _LOCK:
        try:
            cache = _AUTO_MIDDLEWARE.get(owner)
        except TypeError:
            return build()
        if cache is None:
            cache = _AUTO_MIDDLEWARE[owner] = {}
        middleware = cache.get(key)
        if middleware is None:
            middleware = cache[key] = build()
        return middleware


def _wrap_wsgi_callable(cls: Any, framework: str, installer: Any) -> None:
    from .frameworks import WSGIMiddleware

    original = cls.__call__
    if getattr(original, "_strelton_auto", False):
        return

    @functools.wraps(original)
    def _call(self: Any, environ: Any, start_response: Any) -> Any:
        if getattr(self, "_strelton_skip_auto", False):
            return original(self, environ, start_response)

        def build() -> Any:
            installer(self)
            return WSGIMiddleware(
                original.__get__(self, type(self)),
                handler=_HANDLER,
                framework=framework,
                tracing=_TRACING,
                auto=True,
            )

        middleware = _cached_middleware(self, framework, build)
        return middleware(environ, start_response)

    _call._strelton_auto = True
    cls.__call__ = _call


def _wrap_asgi_callable(cls: Any, framework: str, installer: Any) -> None:
    from .frameworks import ASGIMiddleware

    original = cls.__call__
    if getattr(original, "_strelton_auto", False):
        return

    @functools.wraps(original)
    async def _call(self: Any, scope: Any, receive: Any, send: Any) -> Any:
        if (
            not isinstance(scope, dict)
            or scope.get("type") != "http"
            or getattr(self, "_strelton_skip_auto", False)
        ):
            return await original(self, scope, receive, send)

        def build() -> Any:
            installer(self)
            return ASGIMiddleware(
                original.__get__(self, type(self)),
                handler=_HANDLER,
                framework=framework,
                tracing=_TRACING,
                auto=True,
            )

        middleware = _cached_middleware(self, framework, build)
        return await middleware(scope, receive, send)

    _call._strelton_auto = True
    cls.__call__ = _call


def _patch_init(cls: Any, installer: Any) -> None:
    original = cls.__init__
    if getattr(original, "_strelton_auto", False):
        return

    @functools.wraps(original)
    def _init(self: Any, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        installer(self)

    _init._strelton_auto = True
    cls.__init__ = _init


def _install_bottle() -> None:
    import bottle

    from .frameworks import WSGIMiddleware, install_bottle

    _patch_init(bottle.Bottle, install_bottle)

    original = bottle.Bottle.wsgi
    if getattr(original, "_strelton_auto", False):
        return

    def wsgi(self: Any, environ: Any, start_response: Any) -> Any:
        if getattr(self, "_strelton_skip_auto", False):
            return original(self, environ, start_response)
        middleware = getattr(self, "_strelton_auto_middleware", None)
        if middleware is None:
            install_bottle(self)
            middleware = WSGIMiddleware(
                original.__get__(self, type(self)),
                handler=_HANDLER,
                framework="bottle",
                tracing=_TRACING,
                auto=True,
            )
            self._strelton_auto_middleware = middleware
        return middleware(environ, start_response)

    wsgi._strelton_auto = True
    bottle.Bottle.wsgi = wsgi


def _install_falcon() -> None:
    import falcon

    from .frameworks import install_falcon

    app_cls = getattr(falcon, "App", None) or getattr(falcon, "API", None)
    if app_cls is None:
        raise RuntimeError("falcon is not ready")
    _patch_init(app_cls, install_falcon)
    _wrap_wsgi_callable(app_cls, "falcon", install_falcon)


def _install_quart() -> None:
    from quart import Quart

    from .frameworks import install_quart

    _patch_init(Quart, install_quart)
    _wrap_asgi_callable(Quart, "quart", install_quart)


def _install_litestar() -> None:
    from litestar import Litestar

    from .frameworks import install_litestar

    _patch_init(Litestar, install_litestar)
    _wrap_asgi_callable(Litestar, "litestar", install_litestar)


def _install_aiohttp() -> None:
    from aiohttp import web

    from .frameworks import aiohttp_middleware

    original = web.Application.__init__
    if getattr(original, "_strelton_auto", False):
        return

    @functools.wraps(original)
    def _init(self: Any, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        if getattr(self, "_strelton_auto", False):
            return
        if any(getattr(item, "_strelton_auto", False) for item in self.middlewares):
            return
        self.middlewares.append(
            aiohttp_middleware(handler=_HANDLER, tracing=_TRACING, auto=True)
        )
        self._strelton_auto = True

    _init._strelton_auto = True
    web.Application.__init__ = _init


def _install_blacksheep() -> None:
    from blacksheep.server.application import Application

    from .frameworks import install_blacksheep

    def _install(app: Any) -> None:
        install_blacksheep(app)

    _patch_init(Application, _install)
    _wrap_asgi_callable(Application, "blacksheep", _install)


def _install_pyramid() -> None:
    from pyramid.config import Configurator

    from .frameworks import WSGIMiddleware, install_pyramid

    _patch_init(Configurator, install_pyramid)

    original = Configurator.make_wsgi_app
    if getattr(original, "_strelton_auto", False):
        return

    def make_wsgi_app(self: Any, *args: Any, **kwargs: Any) -> Any:
        app = original(self, *args, **kwargs)
        if getattr(app, "_strelton_skip_auto", False):
            return app
        return WSGIMiddleware(
            app,
            handler=_HANDLER,
            framework="pyramid",
            tracing=_TRACING,
            auto=True,
        )

    make_wsgi_app._strelton_auto = True
    Configurator.make_wsgi_app = make_wsgi_app


def _install_cherrypy() -> None:
    import cherrypy

    from .frameworks import install_cherrypy

    install_cherrypy()
    tree_cls = getattr(getattr(cherrypy, "_cptree", None), "Tree", None)
    if tree_cls is not None:
        _wrap_wsgi_callable(tree_cls, "cherrypy", lambda _app: install_cherrypy())


def _install_hug() -> None:
    import hug

    from .frameworks import install_hug

    meta = type(hug.API)
    original = meta.__call__
    if getattr(original, "_strelton_auto", False):
        return

    @functools.wraps(original)
    def _call(cls: Any, *args: Any, **kwargs: Any) -> Any:
        instance = original(cls, *args, **kwargs)
        if _begin_install():
            try:
                install_hug(instance)
            finally:
                _INSTALLING.depth = 0
        return instance

    _call._strelton_auto = True
    meta.__call__ = _call


def _install_robyn() -> None:
    import robyn

    from .frameworks import robyn_instrument

    app_cls = robyn.Robyn
    original_start = app_cls.start
    if getattr(original_start, "_strelton_auto", False):
        return

    @functools.wraps(original_start)
    def _start(self: Any, *args: Any, **kwargs: Any) -> Any:
        robyn_instrument(self, handler=_HANDLER, tracing=_TRACING, auto=True)
        return original_start(self, *args, **kwargs)

    _start._strelton_auto = True
    app_cls.start = _start


def _install_reflex() -> None:
    from reflex.app import App

    from .frameworks import reflex_instrument

    _patch_init(
        App,
        lambda app: reflex_instrument(
            app,
            handler=_HANDLER,
            tracing=_TRACING,
            auto=True,
        ),
    )


def _install_tornado() -> None:
    import tornado.web

    from .frameworks import install_tornado, tornado_middleware

    install_tornado()
    original = tornado.web.RequestHandler._execute
    if getattr(original, "_strelton_auto", False):
        return
    wrapped = tornado_middleware(
        original,
        handler=_HANDLER,
        tracing=_TRACING,
        auto=True,
    )
    wrapped._strelton_auto = True
    tornado.web.RequestHandler._execute = wrapped


def _install_sanic() -> None:
    from sanic import Sanic

    from .frameworks import sanic_instrument

    _patch_init(
        Sanic,
        lambda app: sanic_instrument(
            app,
            handler=_HANDLER,
            tracing=_TRACING,
            auto=True,
        ),
    )


_INSTALLERS = {
    "django": _install_django,
    "ninja": _install_ninja,
    "flask": _install_flask,
    "fastapi": _install_fastapi,
    "starlette": _install_starlette,
    "bottle": _install_bottle,
    "falcon": _install_falcon,
    "quart": _install_quart,
    "litestar": _install_litestar,
    "aiohttp": _install_aiohttp,
    "tornado": _install_tornado,
    "sanic": _install_sanic,
    "celery": _install_celery,
    "sqlalchemy": _install_sqlalchemy,
    "blacksheep": _install_blacksheep,
    "pyramid": _install_pyramid,
    "cherrypy": _install_cherrypy,
    "hug": _install_hug,
    "robyn": _install_robyn,
    "reflex": _install_reflex,
}


__all__ = ["failed_installers", "install_framework_auto"]
