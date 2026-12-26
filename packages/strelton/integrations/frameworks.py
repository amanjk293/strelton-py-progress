from __future__ import annotations

import asyncio
import contextlib
import functools
import inspect
import re
import sys
import time
import urllib.parse
import uuid
import weakref
from collections.abc import Awaitable, Callable
from typing import Any, Optional

from strelton.core.scopes import isolation
from strelton.observability.tracing import continue_trace, start_transaction, tracing_enabled

from .web import (
    _MIDDLEWARE_WRAPPED_ATTRIBUTE,
    ASGIMiddleware,
    WSGIMiddleware,
    _emit_event,
    _request_details,
    _route_from_scope,
    _set_route_override,
    _should_emit,
    report_exception,
    request_context,
)


class _ScopeRequest:

    def __init__(self, scope: dict[str, Any]) -> None:
        self.method = str(scope.get("method", "") or "")
        self.path = str(scope.get("path", "") or "")
        self.scheme = str(scope.get("scheme", "") or "")
        raw_query = scope.get("query_string") or b""
        self.query_string = raw_query.decode("utf-8", "replace") if isinstance(
            raw_query, bytes
        ) else str(raw_query)
        self.headers = _scope_headers(scope)
        try:
            self.content_length = int(self.headers.get("content-length", 0) or 0)
        except (TypeError, ValueError):
            self.content_length = 0
        self.content_type = self.headers.get("content-type", "")
        server = scope.get("server") or ()
        host = self.headers.get("host") or (
            f"{server[0]}:{server[1]}" if len(server) == 2 else ""
        )
        client = scope.get("client") or ()
        self.remote = str(client[0]) if client else ""
        root = str(scope.get("root_path", "") or "")
        self.url = (
            f"{self.scheme or 'http'}://{host}{root}{self.path}" if host else ""
        )


def _scope_headers(scope: dict[str, Any]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in scope.get("headers") or ():
        try:
            headers[key.decode("latin-1").lower()] = value.decode("latin-1")
        except AttributeError:
            continue
    return headers


def _request_query(request: Any) -> Any:
    if request is None:
        return ""
    for attribute in ("query_string", "query"):
        value = getattr(request, attribute, None)
        if value:
            return value
    meta = getattr(request, "META", None)
    if isinstance(meta, dict) and meta.get("QUERY_STRING"):
        return meta["QUERY_STRING"]
    environ = getattr(request, "environ", None)
    if isinstance(environ, dict):
        return environ.get("QUERY_STRING", "")
    return ""


def _request_client_ip(request: Any, headers: dict[str, str]) -> str:
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    if request is None:
        return ""
    for attribute in ("remote", "remote_addr"):
        value = getattr(request, attribute, None)
        if value:
            return str(value)
    client = getattr(request, "client", None)
    if client is not None:
        host = getattr(client, "host", None) or client
        if host:
            return str(host)
    meta = getattr(request, "META", None)
    if isinstance(meta, dict) and meta.get("REMOTE_ADDR"):
        return str(meta["REMOTE_ADDR"])
    return ""


def _request_user(request: Any) -> Optional[dict[str, Any]]:
    if request is None:
        return None
    candidates = (
        getattr(request, "user", None),
        getattr(request, "authenticated_userid", None),
        getattr(request, "login", None),
    )
    for candidate in candidates:
        if candidate is None or candidate is False:
            continue
        if getattr(candidate, "is_authenticated", True) is False:
            continue
        if isinstance(candidate, dict):
            return dict(candidate) or None
        if isinstance(candidate, str):
            return {"id": candidate}
        user: dict[str, Any] = {}
        for attribute in ("id", "pk", "username", "email"):
            value = getattr(candidate, attribute, None)
            if value not in (None, ""):
                user[attribute] = value
        if user:
            return user
    return None


def _request_url(request: Any, path: str, query: Any) -> str:
    if request is None:
        return ""
    url = getattr(request, "url", None)
    if not isinstance(url, str) and url is not None:
        url = str(url)
        if not url.startswith(("http://", "https://")):
            url = None
    if isinstance(url, str) and url:
        return url
    build = getattr(request, "build_absolute_uri", None)
    if callable(build):
        try:
            built = build()
        except Exception:
            built = None
        if isinstance(built, str) and built:
            return built
    base = getattr(request, "base_url", None)
    if isinstance(base, str) and base:
        return base.rstrip("/") + (path or "")
    base = getattr(request, "base", None)
    if isinstance(base, str) and base.startswith(("http://", "https://")):
        return base.rstrip("/") + (path or "")
    environ = getattr(request, "environ", None)
    host = ""
    scheme = "http"
    if isinstance(environ, dict):
        host = str(environ.get("HTTP_HOST") or environ.get("SERVER_NAME") or "")
        scheme = str(environ.get("wsgi.url_scheme") or "http")
    if host and path:
        return f"{scheme}://{host}{path}"
    host = str(getattr(request, "host", "") or "")
    if host and path:
        forwarded = _headers(request).get("x-forwarded-proto", "")
        scheme = str(getattr(request, "scheme", "") or "") or forwarded.split(",")[0].strip()
        return f"{scheme or 'http'}://{host}{path}"
    return ""


def _query_text(query: Any) -> str:
    if isinstance(query, bytes):
        return query.decode("utf-8", "replace")
    if isinstance(query, str):
        return query
    if isinstance(query, dict):
        return urllib.parse.urlencode(query)
    if hasattr(query, "to_dict"):
        try:
            return urllib.parse.urlencode(query.to_dict())
        except Exception:
            return ""
    return ""


def _request_fields(
    request: Any = None,
    *,
    method: Optional[str] = None,
    path: Optional[str] = None,
    route: Optional[str] = None,
    status: int = 500,
) -> dict[str, Any]:
    selected_method = method or str(getattr(request, "method", "") or "")
    selected_path = path or str(getattr(request, "path", "") or "")
    if not selected_path:
        script = str(getattr(request, "script_name", "") or "")
        info = str(getattr(request, "path_info", "") or "")
        selected_path = f"{script.rstrip('/')}{info}"
    selected_route = str(route or selected_path or "")
    if selected_route and not selected_route.startswith("/"):
        selected_route = "/" + selected_route
    headers = _headers(request)
    selected_query = _request_query(request)
    details = _request_details(
        query=selected_query,
        headers=headers,
        client_ip=_request_client_ip(request, headers),
        body_length=getattr(request, "content_length", 0)
        or headers.get("content-length", 0),
        body_type=getattr(request, "content_type", "")
        or headers.get("content-type", ""),
    )
    request_data: dict[str, Any] = {
        "method": selected_method,
        "path": selected_path,
        "route": selected_route,
        "status": status,
        **details,
    }
    query = details.get("query") or ""
    url = _request_url(request, selected_path, selected_query)
    if url:
        head = url.partition("?")[0]
        request_data["url"] = f"{head}?{query}" if query else head
    if isinstance(query, str) and query:
        request_data["query_string"] = query
    fields: dict[str, Any] = {
        "method": selected_method,
        "path": selected_path,
        "route": selected_route,
        "status": status,
        "transaction": f"{selected_method} {selected_route}".strip(),
        "request": request_data,
        **details,
    }
    user = _request_user(request)
    if user is not None:
        fields["user"] = user
        request_data["user"] = user
    return fields


CORE_WSGI_FRAMEWORKS = ("django", "flask")
CORE_ASGI_FRAMEWORKS = ("fastapi", "starlette")
CORE_FRAMEWORKS = CORE_WSGI_FRAMEWORKS + CORE_ASGI_FRAMEWORKS
ASGI_FRAMEWORKS = ("litestar", "quart", "blacksheep", "robyn", "reflex")
WSGI_FRAMEWORKS = ("falcon", "bottle", "pyramid", "cherrypy", "hug")
NATIVE_FRAMEWORKS = ("aiohttp", "sanic", "tornado")
SUPPORTED_FRAMEWORKS = (
    CORE_FRAMEWORKS
    + ASGI_FRAMEWORKS
    + WSGI_FRAMEWORKS
    + NATIVE_FRAMEWORKS
)

_INSTRUMENTED: set[str] = set()
_INSTRUMENTED_APPS: weakref.WeakSet[Any] = weakref.WeakSet()


def _app_instrumented(app: Any) -> bool:
    try:
        return app in _INSTRUMENTED_APPS
    except TypeError:
        return False


def _mark_app_instrumented(app: Any) -> None:
    with contextlib.suppress(TypeError):
        _INSTRUMENTED_APPS.add(app)


def _mark_instrumented(name: str) -> None:
    if name in _INSTRUMENTED:
        return
    _INSTRUMENTED.add(name)
    with contextlib.suppress(Exception):
        from .registry import mark_integration

        mark_integration(name, "INSTRUMENTED")


def _status_code(exc: BaseException, default: int = 500) -> int:
    for attribute in ("status_code", "code", "status"):
        value = getattr(exc, attribute, None)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return default


def _install_django_handlers() -> None:
    from django.core.handlers.asgi import ASGIHandler
    from django.core.handlers.base import BaseHandler
    from django.core.handlers.wsgi import WSGIHandler

    asgi_call = ASGIHandler.__call__
    if not getattr(asgi_call, "_strelton_auto", False):

        async def _asgi_call(self: Any, scope: dict[str, Any], receive: Any, send: Any) -> Any:
            if scope.get("type") != "http" or getattr(
                self, _MIDDLEWARE_WRAPPED_ATTRIBUTE, False
            ):
                return await asgi_call(self, scope, receive, send)
            wrapper = getattr(self, "_strelton_asgi_wrapper", None)
            if wrapper is None:
                wrapper = ASGIMiddleware(
                    asgi_call.__get__(self, type(self)), framework="django", auto=True
                )
                with contextlib.suppress(Exception):
                    object.__setattr__(self, "_strelton_asgi_wrapper", wrapper)
            return await wrapper(scope, receive, send)

        _asgi_call._strelton_auto = True
        ASGIHandler.__call__ = _asgi_call

    wsgi_call = WSGIHandler.__call__
    if not getattr(wsgi_call, "_strelton_auto", False):

        def _wsgi_call(self: Any, environ: dict[str, Any], start_response: Any) -> Any:
            if getattr(self, _MIDDLEWARE_WRAPPED_ATTRIBUTE, False):
                return wsgi_call(self, environ, start_response)
            wrapper = getattr(self, "_strelton_wsgi_wrapper", None)
            if wrapper is None:
                wrapper = WSGIMiddleware(
                    wsgi_call.__get__(self, type(self)), framework="django", auto=True
                )
                with contextlib.suppress(Exception):
                    object.__setattr__(self, "_strelton_wsgi_wrapper", wrapper)
            return wrapper(environ, start_response)

        _wsgi_call._strelton_auto = True
        WSGIHandler.__call__ = _wsgi_call

    get_response = BaseHandler.get_response
    if not getattr(get_response, "_strelton_auto", False):

        def _get_response(self: Any, request: Any) -> Any:
            response = get_response(self, request)
            route = getattr(getattr(request, "resolver_match", None), "route", None)
            if route:
                with contextlib.suppress(Exception):
                    request.environ["strelton.route"] = route
            return response

        _get_response._strelton_auto = True
        BaseHandler.get_response = _get_response

    get_response_async = getattr(BaseHandler, "get_response_async", None)
    if get_response_async is not None and not getattr(
        get_response_async, "_strelton_auto", False
    ):

        async def _get_response_async(self: Any, request: Any) -> Any:
            response = await get_response_async(self, request)
            route = getattr(getattr(request, "resolver_match", None), "route", None)
            if route:
                scope = getattr(request, "scope", None)
                if isinstance(scope, dict):
                    with contextlib.suppress(Exception):
                        scope["strelton.route"] = route
            return response

        _get_response_async._strelton_auto = True
        BaseHandler.get_response_async = _get_response_async


def install_django() -> None:
    if "django" in _INSTRUMENTED:
        return
    from django.core.exceptions import PermissionDenied
    from django.core.signals import got_request_exception
    from django.http import Http404

    def _receiver(sender=None, request=None, **kwargs):
        exc = sys.exc_info()[1]
        if exc is None or isinstance(exc, (Http404, PermissionDenied)):
            return
        resolver = getattr(request, "resolver_match", None)
        route = getattr(resolver, "route", None) or getattr(request, "path", "")
        report_exception(
            exc,
            framework="django",
            **_request_fields(request, route=route),
        )

    got_request_exception.connect(
        _receiver, weak=False, dispatch_uid="strelton.django.errors"
    )
    _install_django_handlers()
    _mark_instrumented("django")


def install_django_ninja() -> None:
    if "django-ninja" in _INSTRUMENTED:
        return
    from ninja.errors import HttpError
    from ninja.main import NinjaAPI

    original = NinjaAPI.on_exception
    if getattr(original, "_strelton_auto", False):
        return

    def on_exception(self: Any, request: Any, exc: BaseException) -> Any:
        if not isinstance(exc, HttpError) and _status_code(exc) >= 500:
            resolver = getattr(request, "resolver_match", None)
            route = getattr(resolver, "route", None) or getattr(request, "path", "")
            with contextlib.suppress(Exception):
                report_exception(
                    exc,
                    framework="django-ninja",
                    **_request_fields(request, route=route),
                )
        return original(self, request, exc)

    on_exception._strelton_auto = True
    NinjaAPI.on_exception = on_exception
    _mark_instrumented("django-ninja")


def install_flask(app: Any) -> None:
    if _app_instrumented(app) or not hasattr(app, "add_url_rule"):
        return
    from flask import got_request_exception
    from werkzeug.exceptions import HTTPException

    def _receiver(sender, exception=None, **kwargs):
        exc = exception or sys.exc_info()[1]
        if exc is None:
            return
        if isinstance(exc, HTTPException) and _status_code(exc) < 500:
            return
        from flask import request

        rule = getattr(request, "url_rule", None)
        route = getattr(rule, "rule", None) or request.path
        report_exception(
            exc,
            framework="flask",
            **_request_fields(request, route=route),
        )

    def _route(**_kwargs: Any) -> None:
        from flask import request

        rule = getattr(request, "url_rule", None)
        path = getattr(rule, "rule", None)
        if path:
            request.environ["strelton.route"] = path

    got_request_exception.connect(_receiver, app, weak=False)
    app.before_request(_route)
    _mark_app_instrumented(app)
    _mark_instrumented("flask")


def install_bottle(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "plugins") or not hasattr(app, "install"):
        return
    import bottle

    class _StreltonBottlePlugin:
        name = "strelton"
        api = 2

        def apply(self, callback, route):
            @functools.wraps(callback)
            def wrapper(*args, **kwargs):
                request = getattr(bottle, "request", None)
                route_rule = getattr(route, "rule", None)
                environ = getattr(request, "environ", None)
                if route_rule and environ is not None:
                    environ["strelton.route"] = route_rule
                try:
                    return callback(*args, **kwargs)
                except bottle.HTTPResponse:
                    raise
                except Exception as exc:
                    report_exception(
                        exc,
                        framework="bottle",
                        **_request_fields(request, route=route_rule),
                    )
                    raise

            return wrapper

    if not any(getattr(plugin, "name", "") == "strelton" for plugin in app.plugins):
        app.install(_StreltonBottlePlugin())
    _mark_app_instrumented(app)
    _mark_instrumented("bottle")


def install_falcon(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "add_error_handler"):
        return
    import falcon

    http_types = tuple(
        value
        for value in (
            getattr(falcon, "HTTPError", None),
            getattr(falcon, "HTTPStatus", None),
        )
        if isinstance(value, type)
    )

    def _handler(request, response, exc, params):
        if http_types and isinstance(exc, http_types):
            raise exc
        route = (
            getattr(request, "uri_template", None)
            or getattr(request, "path", "")
        )
        report_exception(
            exc,
            framework="falcon",
            **_request_fields(request, route=route),
        )
        raise falcon.HTTPInternalServerError()

    app.add_error_handler(Exception, _handler)
    if hasattr(app, "add_middleware"):

        class _RouteStamp:
            def process_resource(
                self, request: Any, response: Any, resource: Any, params: Any
            ) -> None:
                template = getattr(request, "uri_template", None)
                environ = getattr(request, "env", None)
                if template and isinstance(environ, dict):
                    environ["strelton.route"] = template

        with contextlib.suppress(Exception):
            app.add_middleware(_RouteStamp())
    _mark_app_instrumented(app)
    _mark_instrumented("falcon")


def install_quart(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "add_url_rule"):
        return
    from quart import got_request_exception
    from werkzeug.exceptions import HTTPException

    def _receiver(sender, exception=None, **kwargs):
        exc = exception or sys.exc_info()[1]
        if exc is None:
            return
        if isinstance(exc, HTTPException) and _status_code(exc) < 500:
            return
        from quart import request

        rule = getattr(request, "url_rule", None)
        route = getattr(rule, "rule", None) or request.path
        report_exception(
            exc,
            framework="quart",
            **_request_fields(request, route=route),
        )

    got_request_exception.connect(_receiver, app, weak=False)

    async def _stamp_route() -> None:
        from quart import request

        template = getattr(getattr(request, "url_rule", None), "rule", None)
        scope = getattr(request, "scope", None)
        if template and isinstance(scope, dict):
            scope["strelton.route"] = template

    with contextlib.suppress(Exception):
        app.before_request(_stamp_route)
    _mark_app_instrumented(app)
    _mark_instrumented("quart")


def install_litestar(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "after_exception"):
        return
    from litestar.exceptions import HTTPException

    async def _hook(exc, scope, state=None):
        if isinstance(exc, HTTPException) and _status_code(exc) < 500:
            return
        path = str(scope.get("path", "") or "")
        report_exception(
            exc,
            framework="litestar",
            **_request_fields(_ScopeRequest(scope), route=_route_from_scope(scope, path)),
        )

    hooks = getattr(app, "after_exception", None)
    if isinstance(hooks, list):
        hooks.append(_hook)
    else:
        app.after_exception = [*getattr(app, "after_exception", ()), _hook]
    _mark_app_instrumented(app)
    _mark_instrumented("litestar")


def _replace_plain_groups(template: str) -> str:
    parts: list[str] = []
    index = 0
    counter = 0
    length = len(template)
    while index < length:
        char = template[index]
        if char == "\\" and index + 1 < length:
            parts.append(template[index : index + 2])
            index += 2
            continue
        if char != "(":
            parts.append(char)
            index += 1
            continue
        if template.startswith("(?P<", index):
            end = _group_end(template, index)
            if end > 0:
                parts.append("{" + template[index + 4 : template.index(">", index)] + "}")
                index = end + 1
                continue
        if template.startswith("(?", index):
            parts.append(char)
            index += 1
            continue
        end = _group_end(template, index)
        if end < 0:
            parts.append(char)
            index += 1
            continue
        counter += 1
        parts.append("{arg}" if counter == 1 else f"{{arg{counter}}}")
        index = end + 1
        while index < length and template[index] in "+*?":
            index += 1
    return "".join(parts)


def _group_end(template: str, start: int) -> int:
    depth = 0
    index = start
    while index < len(template):
        char = template[index]
        if char == "\\":
            index += 2
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return -1


def _tornado_route(handler: Any) -> str:
    path = str(getattr(getattr(handler, "request", None), "path", "") or "")
    router = getattr(getattr(handler, "application", None), "wildcard_router", None)
    for rule in getattr(router, "rules", ()) or ():
        regex = getattr(getattr(rule, "matcher", None), "regex", None)
        pattern = getattr(regex, "pattern", "")
        if regex is None or not isinstance(pattern, str) or not pattern:
            continue
        try:
            if not regex.match(path):
                continue
        except re.error:
            continue
        return _replace_plain_groups(pattern.rstrip("$").lstrip("^"))
    return path


def install_tornado() -> None:
    if "tornado" in _INSTRUMENTED:
        return
    import tornado.web

    original = tornado.web.RequestHandler.log_exception

    def log_exception(self, typ, value, tb):
        if value is not None and not (
            isinstance(value, tornado.web.HTTPError)
            and _status_code(value) < 500
        ):
            request = getattr(self, "request", None)
            route = _tornado_route(self)
            report_exception(
                value,
                framework="tornado",
                **_request_fields(request, route=route),
            )
        return original(self, typ, value, tb)

    log_exception._strelton_auto = True
    tornado.web.RequestHandler.log_exception = log_exception
    _mark_instrumented("tornado")


def install_sanic(app: Any) -> None:
    ctx = getattr(app, "ctx", None)
    if getattr(ctx, "_strelton_sanic", False) or _app_instrumented(app):
        return
    if not hasattr(app, "exception"):
        return
    from sanic.exceptions import SanicException

    @app.exception(Exception)
    async def _handler(request, exc):
        if not (isinstance(exc, SanicException) and _status_code(exc) < 500):
            route_obj = getattr(request, "route", None)
            route = getattr(route_obj, "path", None) or getattr(request, "path", "")
            report_exception(
                exc,
                framework="sanic",
                **_request_fields(request, route=route),
            )
        return app.error_handler.default(request, exc)

    if ctx is not None:
        ctx._strelton_sanic = True
    _mark_app_instrumented(app)
    _mark_instrumented("sanic")


def _blacksheep_route(application: Any, path: Any) -> str:
    target = _header_text(path)
    router = getattr(application, "router", None)
    for route in getattr(router, "iter_all", lambda: ())() or ():
        try:
            if not route.match_by_path(target.encode("latin-1", "replace")):
                continue
        except Exception:
            continue
        pattern = getattr(route, "mustache_pattern", None) or getattr(route, "pattern", "")
        text = _header_text(pattern)
        if text:
            return text
    return target


def install_blacksheep(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "exception_handler"):
        return
    from blacksheep.server.responses import text

    @app.exception_handler(Exception)
    async def _handler(application, request, exc):
        status = _status_code(exc)
        if status < 500:
            return text("", status=status)
        route = _blacksheep_route(application, getattr(request, "path", ""))
        report_exception(
            exc,
            framework="blacksheep",
            **_request_fields(request, route=route),
        )
        return text("Internal Server Error", status=500)

    async def _stamp(request: Any, handler: Any) -> Any:
        scope = getattr(request, "scope", None)
        if isinstance(scope, dict) and not scope.get("strelton.route"):
            route = _blacksheep_route(app, getattr(request, "path", ""))
            if route:
                scope["strelton.route"] = route
        return await handler(request)

    with contextlib.suppress(Exception):
        app.middlewares.append(_stamp)
    _mark_app_instrumented(app)
    _mark_instrumented("blacksheep")


def _pyramid_tween_factory(
    handler: Callable[..., Any], registry: Any
) -> Callable[..., Any]:
    def _stamp_route(request: Any) -> None:
        route = getattr(request, "matched_route", None)
        pattern = getattr(route, "pattern", None)
        environ = getattr(request, "environ", None)
        if pattern and environ is not None:
            environ["strelton.route"] = pattern

    def _tween(request: Any) -> Any:
        try:
            response = handler(request)
        except Exception as exc:
            from pyramid.httpexceptions import HTTPException

            _stamp_route(request)
            if isinstance(exc, HTTPException) and exc.status_int < 500:
                raise
            route = getattr(request, "matched_route", None)
            route_pattern = getattr(route, "pattern", None) or getattr(
                request, "path", ""
            )
            report_exception(
                exc,
                framework="pyramid",
                **_request_fields(request, route=route_pattern),
            )
            raise
        _stamp_route(request)
        return response

    return _tween


def install_pyramid(config_or_app: Any) -> None:
    if _app_instrumented(config_or_app):
        return
    if not hasattr(config_or_app, "add_tween"):
        return
    config_or_app.add_tween(
        "strelton.integrations.frameworks._pyramid_tween_factory"
    )
    _mark_app_instrumented(config_or_app)
    _mark_instrumented("pyramid")


def _cherrypy_route(request: Any, route: str) -> str:
    call, args = getattr(request, "_strelton_call", (None, ()))
    kwargs = getattr(request, "_strelton_call_kwargs", None) or {}
    if call is None or (not args and not kwargs):
        return route
    if not args:
        return _cherrypy_route_keywords(route, kwargs)
    try:
        parameters = inspect.signature(call).parameters.values()
    except (TypeError, ValueError):
        return route
    named = [
        parameter.name
        for parameter in parameters
        if parameter.name != "self"
        and parameter.kind
        in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if len(args) > len(named):
        return route
    segments = route.split("/")
    tail = segments[len(segments) - len(args) :]
    if [str(arg) for arg in args] != tail:
        return route
    segments[len(segments) - len(args) :] = [f"{{{name}}}" for name in named[: len(args)]]
    return "/".join(segments)


def _cherrypy_route_keywords(route: str, kwargs: dict[str, Any]) -> str:
    segments = route.split("/")
    index = len(segments) - 1
    for name, value in kwargs.items():
        if index < 0 or segments[index] != str(value):
            return route
        segments[index] = f"{{{name}}}"
        index -= 1
    return "/".join(segments)


def install_cherrypy() -> None:
    if "cherrypy" in _INSTRUMENTED:
        return
    try:
        import cherrypy
    except ImportError:
        return

    def _remember() -> None:
        request = cherrypy.serving.request
        handler = getattr(request, "handler", None)
        request._strelton_call = (
            getattr(handler, "callable", None),
            tuple(getattr(handler, "args", ()) or ()),
        )
        request._strelton_call_kwargs = dict(getattr(handler, "kwargs", None) or {})
        script = str(getattr(request, "script_name", "") or "")
        route = _cherrypy_route(request, f"{script}{getattr(request, 'path_info', '')}")
        environ = getattr(request, "wsgi_environ", None)
        if isinstance(environ, dict):
            environ["strelton.route"] = route
        _set_route_override(route)

    def _hook() -> None:
        exc = sys.exc_info()[1]
        if exc is None or isinstance(exc, cherrypy.HTTPError):
            return
        request = cherrypy.serving.request
        script = str(getattr(request, "script_name", "") or "")
        route = _cherrypy_route(request, f"{script}{getattr(request, 'path_info', '')}")
        report_exception(
            exc,
            framework="cherrypy",
            **_request_fields(request, route=route),
        )

    cherrypy.tools.strelton = cherrypy.Tool("before_error_response", _hook)
    cherrypy.tools.strelton_call = cherrypy.Tool("before_handler", _remember)
    cherrypy.config.update({"tools.strelton.on": True, "tools.strelton_call.on": True})
    _mark_instrumented("cherrypy")


def _report_hug_exception(request: Any, exception: BaseException) -> None:
    import falcon

    if isinstance(exception, falcon.HTTPError) and _status_code(exception) < 500:
        raise exception
    route = getattr(request, "uri_template", None) or getattr(request, "path", "")
    report_exception(
        exception,
        framework="hug",
        **_request_fields(request, route=route),
    )
    raise falcon.HTTPInternalServerError()


def install_hug(app: Any) -> None:
    if _app_instrumented(app):
        return

    http = getattr(app, "http", None)
    if http is not None and hasattr(http, "add_exception_handler"):
        import hug

        def _handler(request: Any, response: Any, exception: BaseException) -> None:
            _report_hug_exception(request, exception)

        hug.route.API(app).exception(Exception)(_handler)
    elif hasattr(app, "add_exception_handler"):
        app.add_exception_handler(
            Exception,
            lambda request, response, exception, **kwargs: _report_hug_exception(
                request, exception
            ),
        )
    elif hasattr(app, "add_error_handler"):
        app.add_error_handler(
            Exception,
            lambda exception, request, response, params: _report_hug_exception(
                request, exception
            ),
        )
    else:
        return
    _mark_app_instrumented(app)
    _mark_instrumented("hug")


def install_robyn(app: Any) -> None:
    if _app_instrumented(app):
        return
    if not hasattr(app, "exception"):
        return
    import robyn

    def _handler(exc):
        report_exception(exc, framework="robyn")
        return robyn.Response(status_code=500, description="Internal Server Error")

    app.exception(_handler)
    for route in getattr(getattr(app, "router", None), "routes", ()):
        function = getattr(route, "function", None)
        handler_fn = getattr(function, "handler", None)
        closure = getattr(handler_fn, "__closure__", None) or ()
        freevars = getattr(getattr(handler_fn, "__code__", None), "co_freevars", ())
        cells = dict(zip(freevars, closure))
        if "exception_handler" in cells:
            with contextlib.suppress(AttributeError, TypeError):
                cells["exception_handler"].cell_contents = _handler
        if "wrapped_handler" in cells and not getattr(
            cells["wrapped_handler"].cell_contents, "_strelton_wrapped", False
        ):
            original = cells["wrapped_handler"].cell_contents
            route_path = str(getattr(route, "route", "") or "")
            route_type = getattr(route, "route_type", None)
            route_method = str(
                getattr(route_type, "name", None)
                or getattr(route_type, "value", None)
                or route_type
                or ""
            ).rsplit(".", 1)[-1]

            def _wrap(
                original_fn: Callable[..., Any],
                *,
                is_async: bool,
                _method: str = route_method,
                _path: str = route_path,
            ) -> Any:
                if is_async:

                    @functools.wraps(original_fn)
                    async def _async_wrapper(*args: Any, **kwargs: Any) -> Any:
                        try:
                            return await original_fn(*args, **kwargs)
                        except Exception as exc:
                            request = args[0] if args else None
                            report_exception(
                                exc,
                                framework="robyn",
                                **_request_fields(
                                    request,
                                    method=_method,
                                    path=_path,
                                    route=_path,
                                ),
                            )
                            raise

                    _async_wrapper._strelton_wrapped = True
                    return _async_wrapper

                @functools.wraps(original_fn)
                def _sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                    try:
                        return original_fn(*args, **kwargs)
                    except Exception as exc:
                        request = args[0] if args else None
                        report_exception(
                            exc,
                            framework="robyn",
                            **_request_fields(
                                request,
                                method=_method,
                                path=_path,
                                route=_path,
                            ),
                        )
                        raise

                _sync_wrapper._strelton_wrapped = True
                return _sync_wrapper

            with contextlib.suppress(AttributeError, TypeError):
                cells["wrapped_handler"].cell_contents = _wrap(
                    original, is_async=bool(getattr(function, "is_async", False))
                )
    _mark_app_instrumented(app)
    _mark_instrumented("robyn")


def detect_framework(modules: Optional[list[str]] = None) -> Optional[str]:
    loaded = set(modules if modules is not None else sys.modules)
    for name in SUPPORTED_FRAMEWORKS:
        if name in loaded:
            return name
    return None


def instrument_framework(
    app: Any,
    framework: str,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    name = framework.lower()
    if name == "django":
        return django_instrument(app, handler=handler, tracing=tracing)
    if name == "flask":
        return flask_instrument(app, handler=handler, tracing=tracing)
    if name == "fastapi":
        return fastapi_instrument(app, handler=handler, tracing=tracing)
    if name == "starlette":
        return starlette_instrument(app, handler=handler, tracing=tracing)
    if name == "sanic":
        return sanic_instrument(app, handler=handler, tracing=tracing)
    if name == "bottle":
        return bottle_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "falcon":
        return falcon_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "quart":
        return quart_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "litestar":
        return litestar_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "pyramid":
        return pyramid_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "cherrypy":
        return cherrypy_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "hug":
        return hug_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "robyn":
        if callable(app) and not hasattr(app, "start"):
            return ASGIMiddleware(
                app,
                handler=handler,
                framework=name,
                tracing=tracing,
                slow_ms=slow_ms,
            )
        return robyn_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "reflex":
        if callable(app) and not hasattr(app, "api_transformer"):
            return ASGIMiddleware(
                app,
                handler=handler,
                framework=name,
                tracing=tracing,
                slow_ms=slow_ms,
            )
        return reflex_instrument(
            app, handler=handler, tracing=tracing, slow_ms=slow_ms
        )
    if name == "aiohttp":
        return aiohttp_middleware(handler=handler, tracing=tracing)
    if name == "tornado":
        install_tornado()
        return app
    if name in ASGI_FRAMEWORKS:
        return ASGIMiddleware(
            app,
            handler=handler,
            framework=name,
            tracing=tracing,
            slow_ms=slow_ms,
        )
    if name in WSGI_FRAMEWORKS:
        return WSGIMiddleware(
            app,
            handler=handler,
            framework=name,
            tracing=tracing,
            slow_ms=slow_ms,
        )
    raise ValueError(f"unsupported framework: {framework}")


def django_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    install_django()
    return WSGIMiddleware(app, handler=handler, framework="django", tracing=tracing)


def django_asgi_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    install_django()
    return ASGIMiddleware(app, handler=handler, framework="django", tracing=tracing)


def flask_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    install_flask(app)
    return WSGIMiddleware(app, handler=handler, framework="flask", tracing=tracing)


def fastapi_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    _mark_instrumented("fastapi")
    return ASGIMiddleware(app, handler=handler, framework="fastapi", tracing=tracing)


def starlette_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    _mark_instrumented("starlette")
    return ASGIMiddleware(app, handler=handler, framework="starlette", tracing=tracing)


def aiohttp_middleware(
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    auto: bool = False,
) -> Callable[..., Awaitable[Any]]:
    on_event = handler
    _mark_instrumented("aiohttp")
    from aiohttp import web

    @web.middleware
    async def middleware(
        request: Any,
        handler: Callable[..., Awaitable[Any]],
    ) -> Any:
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        method = str(getattr(request, "method", ""))
        path = str(getattr(request, "path", ""))
        event = _event("aiohttp", request_id, method, path)
        route_obj = getattr(getattr(request, "match_info", None), "route", None)
        resource = getattr(route_obj, "resource", None)
        route = getattr(resource, "canonical", None) or path
        event["route"] = route
        span = _start_span(event, tracing, _headers(request))
        try:
            with request_context(
                method=method,
                path=path,
                route=route,
                scheme=str(getattr(request, "scheme", "") or ""),
                query=str(getattr(request, "query_string", "") or ""),
                headers=_headers(request),
            ), isolation(request_id=request_id, http_method=method, http_path=path):
                try:
                    response = await handler(request)
                except (web.HTTPException, asyncio.CancelledError):
                    raise
                except Exception as exc:
                    report_exception(
                        exc,
                        framework="aiohttp",
                        **_request_fields(request, route=route),
                    )
                    if span is not None:
                        span.set_status("error", type(exc).__name__)
                    raise
            event["status"] = int(getattr(response, "status", 0) or 0)
            return response
        finally:
            _finish(event, span, started, on_event, auto)

    middleware._strelton_auto = True
    return middleware


def sanic_middleware(
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    auto: bool = False,
) -> tuple[Callable[..., Awaitable[Any]], Callable[..., Awaitable[Any]]]:
    async def request_middleware(request: Any) -> None:
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        method = str(getattr(request, "method", ""))
        path = str(getattr(request, "path", ""))
        event = _event("sanic", request_id, method, path)
        route = getattr(getattr(request, "route", None), "path", None) or path
        event["route"] = route if route.startswith("/") else f"/{route}"
        span = _start_span(event, tracing, _headers(request))
        request.ctx.strelton_request = (event, span, started)
        return None

    async def response_middleware(request: Any, response: Any) -> Any:
        data = getattr(request.ctx, "strelton_request", None)
        if data is None:
            return response
        event, span, started = data
        event["status"] = int(getattr(response, "status", 0) or 0)
        _finish(event, span, started, handler, auto)
        return response

    return request_middleware, response_middleware


def sanic_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    auto: bool = False,
) -> Any:
    install_sanic(app)
    if getattr(getattr(app, "ctx", None), "_strelton_middleware", False):
        return app
    request_middleware, response_middleware = sanic_middleware(
        handler=handler,
        tracing=tracing,
        auto=auto,
    )
    app.register_middleware(request_middleware, "request")
    app.register_middleware(response_middleware, "response")
    app.ctx._strelton_middleware = True
    return app


def tornado_middleware(
    function: Callable[..., Awaitable[Any]],
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    auto: bool = False,
) -> Callable[..., Awaitable[Any]]:
    _mark_instrumented("tornado")

    @functools.wraps(function)
    async def wrapper(request_handler: Any, *args: Any, **kwargs: Any) -> Any:
        import tornado.web

        request = getattr(request_handler, "request", None)
        if getattr(request, "_strelton_request_event", False):
            return await function(request_handler, *args, **kwargs)
        if request is not None:
            with contextlib.suppress(Exception):
                request._strelton_request_event = True
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        method = str(getattr(request, "method", ""))
        path = str(getattr(request, "path", ""))
        route = _tornado_route(request_handler)
        event = _event("tornado", request_id, method, path)
        event["route"] = route
        span = _start_span(event, tracing, _headers(request))
        try:
            with request_context(
                method=method,
                path=path,
                route=route,
            ), isolation(request_id=request_id, http_method=method, http_path=path):
                return await function(request_handler, *args, **kwargs)
        except asyncio.CancelledError:
            raise
        except tornado.web.HTTPError as exc:
            if _status_code(exc) >= 500:
                report_exception(
                    exc,
                    framework="tornado",
                    **_request_fields(request, route=path),
                )
            raise
        except Exception as exc:
            report_exception(
                exc,
                framework="tornado",
                **_request_fields(request, route=path),
            )
            if span is not None:
                span.set_status("error", type(exc).__name__)
            raise
        finally:
            _finish(event, span, started, handler, auto)

    return wrapper


def _event(framework: str, request_id: str, method: str, path: str) -> dict[str, Any]:
    return {
        "type": "request",
        "framework": framework,
        "request_id": request_id,
        "method": method,
        "path": path,
        "status": 0,
        "duration_ms": 0.0,
    }


def _start_span(
    event: dict[str, Any],
    tracing: Optional[bool],
    headers: dict[str, str],
) -> Any:
    use_tracing = tracing_enabled() if tracing is None else tracing
    if not use_tracing:
        return None
    span = start_transaction(
        f"{event['method']} {event['path']}",
        op="http.server",
        attributes={
            "http.method": event["method"],
            "http.path": event["path"],
        },
        trace_context=continue_trace(headers),
    )
    span.__enter__()
    return span


def _finish(
    event: dict[str, Any],
    span: Any,
    started: float,
    handler: Optional[Callable[[dict[str, Any]], None]],
    auto: bool = False,
) -> None:
    event["duration_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
    if span is not None:
        span.set_attribute("http.status_code", event["status"])
        if event["status"] >= 500:
            span.set_status("error", f"HTTP {event['status']}")
        elif event["status"]:
            span.set_status("ok")
        span.finish()
    if _should_emit(event, handler, auto):
        _emit_event(handler, event)


def _header_text(value: Any) -> str:
    return value.decode("latin-1", "replace") if isinstance(value, bytes) else str(value)


def _headers(request: Any) -> dict[str, str]:
    headers = getattr(request, "headers", None)
    if not headers:
        return {}
    try:
        return {
            _header_text(key).lower(): _header_text(value)
            for key, value in headers.items()
        }
    except Exception:
        return {}


def litestar_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
    auto: bool = False,
) -> Any:
    install_litestar(app)
    return ASGIMiddleware(
        app,
        handler=handler,
        framework="litestar",
        tracing=tracing,
        slow_ms=slow_ms,
        auto=auto,
    )


def quart_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
    auto: bool = False,
) -> Any:
    install_quart(app)
    return ASGIMiddleware(
        app,
        handler=handler,
        framework="quart",
        tracing=tracing,
        slow_ms=slow_ms,
        auto=auto,
    )


def blacksheep_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
    auto: bool = False,
) -> Any:
    install_blacksheep(app)
    return ASGIMiddleware(
        app,
        handler=handler,
        framework="blacksheep",
        tracing=tracing,
        slow_ms=slow_ms,
        auto=auto,
    )


def robyn_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
    auto: bool = False,
) -> Any:
    install_robyn(app)
    return app


def reflex_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
    auto: bool = False,
) -> Any:
    if _app_instrumented(app):
        return app
    _mark_instrumented("reflex")
    _mark_app_instrumented(app)
    previous = getattr(app, "api_transformer", None)

    def _transformer(asgi_app: Callable[..., Awaitable[Any]]) -> Any:
        if previous is not None:
            asgi_app = previous(asgi_app)
        return ASGIMiddleware(
            asgi_app,
            handler=handler,
            framework="reflex",
            tracing=tracing,
            slow_ms=slow_ms,
            auto=auto,
        )

    app.api_transformer = _transformer
    return app


def falcon_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    install_falcon(app)
    return WSGIMiddleware(
        app,
        handler=handler,
        framework="falcon",
        tracing=tracing,
        slow_ms=slow_ms,
    )


def pyramid_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    if hasattr(app, "add_tween"):
        install_pyramid(app)
        return app
    return WSGIMiddleware(
        app,
        handler=handler,
        framework="pyramid",
        tracing=tracing,
        slow_ms=slow_ms,
    )


def bottle_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    install_bottle(app)
    return WSGIMiddleware(
        app,
        handler=handler,
        framework="bottle",
        tracing=tracing,
        slow_ms=slow_ms,
    )


def cherrypy_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    install_cherrypy()
    return WSGIMiddleware(
        app,
        handler=handler,
        framework="cherrypy",
        tracing=tracing,
        slow_ms=slow_ms,
    )


def _install_hug_falcon4_error_serializer(http: Any, app: Any) -> None:
    try:
        import falcon

        major = int(str(falcon.__version__).split(".", 1)[0])
    except (ImportError, AttributeError, ValueError):
        return
    if major < 4 or not hasattr(app, "set_error_serializer"):
        return
    output_format = getattr(http, "output_format", None)
    if output_format is None:
        return

    def error_serializer(request: Any, response: Any, error: Any) -> None:
        response.content_type = output_format.content_type
        response.text = output_format(
            {"errors": {error.title: error.description}}, request, response
        )

    app.set_error_serializer(error_serializer)


def hug_instrument(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
    slow_ms: float = 500.0,
) -> Any:
    install_hug(app)
    http = getattr(app, "http", None)
    if http is not None and hasattr(http, "server"):
        app = http.server()
        _install_hug_falcon4_error_serializer(http, app)
    return WSGIMiddleware(
        app,
        handler=handler,
        framework="hug",
        tracing=tracing,
        slow_ms=slow_ms,
    )


__all__ = [
    "ASGI_FRAMEWORKS",
    "CORE_ASGI_FRAMEWORKS",
    "CORE_FRAMEWORKS",
    "CORE_WSGI_FRAMEWORKS",
    "NATIVE_FRAMEWORKS",
    "SUPPORTED_FRAMEWORKS",
    "WSGI_FRAMEWORKS",
    "aiohttp_middleware",
    "blacksheep_instrument",
    "bottle_instrument",
    "cherrypy_instrument",
    "detect_framework",
    "django_asgi_instrument",
    "django_instrument",
    "falcon_instrument",
    "fastapi_instrument",
    "flask_instrument",
    "hug_instrument",
    "install_blacksheep",
    "install_bottle",
    "install_cherrypy",
    "install_django",
    "install_django_ninja",
    "install_falcon",
    "install_flask",
    "install_hug",
    "install_litestar",
    "install_pyramid",
    "install_quart",
    "install_robyn",
    "install_sanic",
    "install_tornado",
    "instrument_framework",
    "litestar_instrument",
    "pyramid_instrument",
    "quart_instrument",
    "reflex_instrument",
    "robyn_instrument",
    "sanic_instrument",
    "sanic_middleware",
    "starlette_instrument",
    "tornado_middleware",
]
