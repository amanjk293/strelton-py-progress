from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import inspect
import time
import uuid
from collections.abc import Awaitable, Callable, Iterator, Mapping
from typing import Any, Optional

from strelton.core.scopes import isolation
from strelton.core.stack import capture_exception
from strelton.observability.tracing import continue_trace, start_transaction, tracing_enabled

_REQUEST_CONTEXT: contextvars.ContextVar[Optional[dict[str, Any]]] = (
    contextvars.ContextVar("strelton_request_context", default=None)
)
_ROUTE_OVERRIDE: contextvars.ContextVar[str] = contextvars.ContextVar(
    "strelton_route_override", default=""
)


@contextlib.contextmanager
def request_context(**values: Any) -> Iterator[None]:
    token = _REQUEST_CONTEXT.set(dict(values))
    try:
        yield
    finally:
        _REQUEST_CONTEXT.reset(token)


def _set_request_route(route: str) -> None:
    context = _REQUEST_CONTEXT.get()
    if not context or not route or context.get("route") == route:
        return
    _REQUEST_CONTEXT.set({**context, "route": route})


def current_request_context() -> dict[str, Any]:
    return dict(_REQUEST_CONTEXT.get() or {})


_REQUEST_HEADER_ALLOW = frozenset(
    {
        "accept",
        "accept-encoding",
        "accept-language",
        "content-type",
        "host",
        "referer",
        "user-agent",
        "x-correlation-id",
        "x-request-id",
    }
)


def _safe_request_headers(headers: Any) -> dict[str, str]:
    if not headers:
        return {}
    selected: dict[str, str] = {}
    for key, value in headers.items():
        name = str(key).lower()
        if name not in _REQUEST_HEADER_ALLOW:
            continue
        text = (
            value.decode("latin-1", "replace")
            if isinstance(value, bytes)
            else str(value)
        )
        selected[name] = text[:512]
    return selected


def _scrub_query(value: Any) -> str:
    if isinstance(value, Mapping):
        return "&".join(f"{key}=<redacted>" for key in value)
    text = (
        value.decode("latin-1", "replace")
        if isinstance(value, bytes)
        else str(value or "")
    )
    if not text:
        return ""
    parts: list[str] = []
    for pair in text.split("&"):
        key, separator, _ = pair.partition("=")
        parts.append(f"{key}=<redacted>" if separator else key)
    return "&".join(parts)


def _request_details(
    *,
    query: Any = "",
    headers: Any = None,
    client_ip: Any = "",
    body_length: Any = 0,
    body_type: Any = "",
) -> dict[str, Any]:
    details: dict[str, Any] = {}
    scrubbed = _scrub_query(query)
    if scrubbed:
        details["query"] = scrubbed
    safe_headers = _safe_request_headers(headers)
    if safe_headers:
        details["headers"] = safe_headers
    if client_ip:
        details["client_ip"] = str(client_ip)[:128]
    length = 0
    try:
        length = max(0, int(body_length or 0))
    except (TypeError, ValueError):
        length = 0
    content_type = str(body_type or "")[:128]
    if length or content_type:
        details["body"] = {"length": length, "content_type": content_type}
    return details


def _context_extra() -> dict[str, Any]:
    context = current_request_context()
    if not context:
        return {}
    method = str(context.get("method") or "")
    route = str(context.get("route") or context.get("path") or "")
    status = int(context.get("status") or 0) or 500
    request: dict[str, Any] = {
        "method": method,
        "path": str(context.get("path") or route),
        "route": route,
        "status": status,
    }
    request.update(
        _request_details(
            query=context.get("query", ""),
            headers=context.get("headers"),
            client_ip=context.get("client_ip", ""),
            body_length=context.get("body_length", 0),
            body_type=context.get("body_type", ""),
        )
    )
    query = request.get("query") or ""
    host = (request.get("headers") or {}).get("host", "")
    if host:
        head = f"{context.get('scheme') or 'http'}://{host}{request['path']}"
        request["url"] = f"{head}?{query}" if query else head
    if isinstance(query, str) and query:
        request["query_string"] = query
    extra: dict[str, Any] = {
        "method": method,
        "path": str(context.get("path") or route),
        "route": route,
        "status": status,
        "transaction": f"{method} {route}".strip(),
        "request": request,
    }
    for key in ("query", "headers", "client_ip", "body", "user"):
        if key in request:
            extra[key] = request[key]
    if context.get("user") is not None:
        extra["user"] = context["user"]
    return extra


def _status_code(status: str) -> int:
    try:
        return int(status.split(" ", 1)[0])
    except (ValueError, IndexError):
        return 0


def _emit(
    handler: Callable[[dict[str, Any]], None],
    event: dict[str, Any],
) -> None:
    try:
        handler(event)
    except Exception:
        return


def _request_events_enabled() -> bool:
    try:
        from strelton._facade import _request_events_enabled

        return _request_events_enabled()
    except Exception:
        return False


def _should_emit(
    event: dict[str, Any],
    handler: Optional[Callable[[dict[str, Any]], None]],
    auto: bool = False,
) -> bool:
    if handler is not None and not auto:
        return True
    if event.get("type") != "request":
        return True
    return _request_events_enabled()


def _emit_event(
    handler: Optional[Callable[[dict[str, Any]], None]],
    event: dict[str, Any],
) -> None:
    if handler is not None:
        _emit(handler, event)
        return
    try:
        import strelton

        strelton.capture_event(event)
    except Exception:
        return


_DEFAULT_SLOW_MS = 500.0
_MAX_ID = 128
_CORRELATION_HEADERS = (
    "x-request-id",
    "x-correlation-id",
    "x-trace-id",
    "traceparent",
)
_MIDDLEWARE_WRAPPED_ATTRIBUTE = "_strelton_middleware_wrapped"
_CAPTURED_ATTRIBUTE = "__strelton_captured__"


def _text(value: Any, limit: int = _MAX_ID) -> str:
    if value is None:
        return ""
    text = (
        value.decode("latin-1", "replace")
        if isinstance(value, bytes)
        else str(value)
    )
    text = "".join(
        character
        for character in text.strip()
        if character.isalnum() or character in "-_.:/"
    )
    return text[:limit]


def _request_id(headers: dict[str, str]) -> str:
    for name in _CORRELATION_HEADERS:
        value = _text(headers.get(name, ""))
        if value:
            return value
    return uuid.uuid4().hex


def _route_from_scope(scope: dict[str, Any], fallback: str) -> str:
    stamped = scope.get("strelton.route")
    if isinstance(stamped, str) and stamped:
        return stamped if stamped.startswith("/") else f"/{stamped}"
    template = scope.get("path_template")
    if isinstance(template, str) and template:
        return template
    route = scope.get("route")
    if isinstance(route, str):
        return route
    for attribute in ("path_format", "path"):
        value = getattr(route, attribute, None)
        if isinstance(value, str) and value:
            return value
    handler = scope.get("route_handler")
    paths = getattr(handler, "paths", None)
    if paths:
        first = next(iter(sorted(str(item) for item in paths)), "")
        if first:
            return first
    endpoint = scope.get("endpoint")
    name = getattr(endpoint, "__name__", None)
    return str(name) if isinstance(name, str) and name else fallback


def _set_route_override(route: str) -> None:
    if route:
        _ROUTE_OVERRIDE.set(route)


def _route_from_environ(environ: dict[str, Any], fallback: str) -> str:
    override = _ROUTE_OVERRIDE.get()
    if override:
        return override if override.startswith("/") else f"/{override}"
    value = environ.get("strelton.route")
    if isinstance(value, str) and value:
        return value if value.startswith("/") else f"/{value}"
    return fallback


def _append_header(
    headers: list[tuple[Any, Any]],
    name: Any,
    value: Any,
) -> list[tuple[Any, Any]]:
    lowered = (
        name.decode("latin-1") if isinstance(name, bytes) else str(name)
    ).lower()
    for key, _ in headers:
        key_name = (
            key.decode("latin-1") if isinstance(key, bytes) else str(key)
        ).lower()
        if key_name == lowered:
            return headers
    return [*headers, (name, value)]


def _mark_captured(exc: BaseException) -> None:
    with contextlib.suppress(Exception):
        setattr(exc, _CAPTURED_ATTRIBUTE, True)


def _is_captured(exc: BaseException) -> bool:
    return bool(getattr(exc, _CAPTURED_ATTRIBUTE, False))


def _refresh_route(event: dict[str, Any], scope: dict[str, Any], span: Any) -> None:
    resolved = _route_from_scope(scope, event.get("route") or "")
    if not resolved or resolved == event.get("route"):
        return
    event["route"] = resolved
    _set_request_route(resolved)
    if span is not None:
        span.set_attribute("http.route", resolved)
        span.name = f"{event.get('method', '')} {resolved}".strip()


def _capture(exc: BaseException, event: dict[str, Any], span: Any) -> None:
    if _is_captured(exc):
        event["exception"] = capture_exception(exc)
        return
    _mark_captured(exc)
    extra = _context_extra()
    framework = event.get("framework")
    if framework:
        extra["framework"] = framework
        extra.setdefault("tags", {})["framework"] = framework
    try:
        import strelton

        if not strelton.capture_exception(exc, **extra):
            event["exception"] = capture_exception(exc)
    except Exception:
        event["exception"] = capture_exception(exc)
    _mark_captured(exc)
    if span is not None:
        span.set_status("error", type(exc).__name__)


def report_exception(
    exc: BaseException,
    *,
    framework: Optional[str] = None,
    mechanism: str = "framework",
    **extra: Any,
) -> Optional[str]:
    if not isinstance(exc, BaseException) or _is_captured(exc):
        return None
    _mark_captured(exc)
    if framework:
        extra.setdefault("framework", framework)
    extra.setdefault("mechanism", mechanism)
    for key, value in _context_extra().items():
        extra.setdefault(key, value)
    if "tags" not in extra:
        extra["tags"] = {}
    if framework and "framework" not in extra["tags"]:
        extra["tags"]["framework"] = framework
    try:
        import strelton

        event_id = strelton.capture_exception(exc, **extra)
    except Exception:
        return None
    if event_id:
        _mark_captured(exc)
        if framework:
            with contextlib.suppress(Exception):
                from strelton.integrations.registry import mark_integration

                mark_integration(framework, "VERIFIED")
    return event_id


def _finish(
    event: dict[str, Any],
    span: Any,
    started: float,
    handler: Optional[Callable[[dict[str, Any]], None]],
    slow_ms: float,
    auto: bool = False,
) -> None:
    event["duration_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
    event["slow"] = event["duration_ms"] >= slow_ms
    if span is not None:
        span.set_attribute("http.duration_ms", event["duration_ms"])
        span.set_attribute("http.slow", event["slow"])
        if event.get("route"):
            span.set_attribute("http.route", event["route"])
        span.finish()
    if _should_emit(event, handler, auto):
        _emit_event(handler, event)


def _background_event(exc: BaseException) -> dict[str, Any]:
    return {
        "type": "background",
        "event_type": "exception",
        "level": "error",
        "mechanism": "background_task",
        "exception": capture_exception(exc),
    }


def _emit_background(
    event: dict[str, Any],
    handler: Optional[Callable[[dict[str, Any]], None]],
) -> None:
    _emit_event(handler, event)


def _wsgi_span_attributes(environ: dict[str, Any]) -> dict[str, Any]:
    method = str(environ.get("REQUEST_METHOD", "")).upper()
    path = str(environ.get("PATH_INFO", "") or "/")
    scheme = str(environ.get("wsgi.url_scheme", "") or "http")
    host = str(environ.get("HTTP_HOST") or environ.get("SERVER_NAME") or "")
    attributes: dict[str, Any] = {
        "http.method": method,
        "http.path": path,
        "http.request.method": method,
        "url.path": path,
        "network.protocol.name": scheme,
    }
    if host:
        attributes["server.address"] = host
        attributes["url.full"] = f"{scheme}://{host}{path}"
    port = environ.get("SERVER_PORT")
    if port:
        with contextlib.suppress(TypeError, ValueError):
            attributes["server.port"] = int(port)
    client = environ.get("REMOTE_ADDR")
    if client:
        attributes["client.address"] = str(client)
    user_agent = environ.get("HTTP_USER_AGENT")
    if user_agent:
        attributes["user_agent.original"] = str(user_agent)
    return attributes


def _asgi_span_attributes(scope: dict[str, Any], path: str) -> dict[str, Any]:
    method = str(scope.get("method", "")).upper()
    scheme = str(scope.get("scheme", "") or "http")
    headers = _asgi_trace_headers(scope)
    host = headers.get("host", "")
    attributes: dict[str, Any] = {
        "http.method": method,
        "http.path": path,
        "http.request.method": method,
        "url.path": path,
        "network.protocol.name": scheme,
    }
    if host:
        attributes["server.address"] = host
        attributes["url.full"] = f"{scheme}://{host}{path}"
        if ":" in host:
            _, _, port = host.rpartition(":")
            if port.isdigit():
                attributes["server.port"] = int(port)
    client = scope.get("client")
    if client:
        attributes["client.address"] = str(client[0])
    user_agent = headers.get("user-agent")
    if user_agent:
        attributes["user_agent.original"] = user_agent
    return attributes


def _wsgi_request_headers(environ: dict[str, Any]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in environ.items():
        if not key.startswith("HTTP_"):
            continue
        name = key[5:].lower().replace("_", "-")
        headers[name] = str(value)
    if environ.get("CONTENT_TYPE"):
        headers["content-type"] = str(environ["CONTENT_TYPE"])
    if environ.get("CONTENT_LENGTH"):
        headers["content-length"] = str(environ["CONTENT_LENGTH"])
    return headers


def _wsgi_client_ip(environ: dict[str, Any], headers: dict[str, str]) -> str:
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return str(environ.get("REMOTE_ADDR") or "")


def _wsgi_trace_headers(environ: dict[str, Any]) -> dict[str, str]:
    return {
        "traceparent": environ.get("HTTP_TRACEPARENT", ""),
        "tracestate": environ.get("HTTP_TRACESTATE", ""),
        "baggage": environ.get("HTTP_BAGGAGE", ""),
        "b3": environ.get("HTTP_B3", ""),
        "x-b3-traceid": environ.get("HTTP_X_B3_TRACEID", ""),
        "x-b3-spanid": environ.get("HTTP_X_B3_SPANID", ""),
        "x-b3-sampled": environ.get("HTTP_X_B3_SAMPLED", ""),
    }


def _asgi_client_ip(scope: dict[str, Any], headers: dict[str, str]) -> str:
    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    client = scope.get("client")
    if isinstance(client, (tuple, list)) and client:
        return str(client[0])
    return ""


def _asgi_trace_headers(scope: dict[str, Any]) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, value in scope.get("headers", []):
        name = (
            key.decode("latin-1").lower()
            if isinstance(key, bytes)
            else str(key).lower()
        )
        text = (
            value.decode("latin-1")
            if isinstance(value, bytes)
            else str(value)
        )
        headers[name] = text
    return headers


class WSGIMiddleware:
    def __init__(
        self,
        app: Callable[..., Any],
        handler: Optional[Callable[[dict[str, Any]], None]] = None,
        framework: str = "wsgi",
        tracing: Optional[bool] = None,
        slow_ms: float = _DEFAULT_SLOW_MS,
        auto: bool = False,
    ) -> None:
        self._app = app
        self._handler = handler
        self._auto = auto
        self._framework = framework
        self._tracing = tracing
        self._slow_ms = max(0.0, float(slow_ms))
        with contextlib.suppress(Exception):
            object.__setattr__(app, _MIDDLEWARE_WRAPPED_ATTRIBUTE, True)
        if not auto:
            with contextlib.suppress(Exception):
                object.__setattr__(app, "_strelton_skip_auto", True)

    def __call__(self, environ: dict[str, Any], start_response: Callable[..., Any]) -> Any:
        started = time.perf_counter()
        route_token = _ROUTE_OVERRIDE.set("")
        request_id = _request_id(
            {
                "x-request-id": str(environ.get("HTTP_X_REQUEST_ID", "")),
                "x-correlation-id": str(environ.get("HTTP_X_CORRELATION_ID", "")),
                "traceparent": str(environ.get("HTTP_TRACEPARENT", "")),
            }
        )
        status_holder = {"status": 0}

        def capture_start_response(
            status: str,
            headers: list[tuple[str, str]],
            exc_info: Any = None,
        ) -> Any:
            status_holder["status"] = _status_code(status)
            updated = _append_header(list(headers), "x-request-id", request_id)
            if exc_info is None:
                return start_response(status, updated)
            return start_response(status, updated, exc_info)

        path = str(environ.get("PATH_INFO", ""))
        request_headers = _wsgi_request_headers(environ)
        details = _request_details(
            query=environ.get("QUERY_STRING", ""),
            headers=request_headers,
            client_ip=_wsgi_client_ip(environ, request_headers),
            body_length=environ.get("CONTENT_LENGTH", 0),
            body_type=environ.get("CONTENT_TYPE", ""),
        )
        event: dict[str, Any] = {
            "type": "request",
            "framework": self._framework,
            "request_id": request_id,
            "correlation_id": request_id,
            "method": environ.get("REQUEST_METHOD", ""),
            "path": path,
            "route": _route_from_environ(environ, path),
            "status": 0,
            "duration_ms": 0.0,
            "slow": False,
            "threshold_ms": self._slow_ms,
            **details,
        }
        started_route = event["route"]
        use_tracing = tracing_enabled() if self._tracing is None else self._tracing
        span = None
        if use_tracing:
            span = start_transaction(
                f"{event['method']} {event['route']}",
                op="http.server",
                attributes=_wsgi_span_attributes(environ),
                trace_context=continue_trace(_wsgi_trace_headers(environ)),
            )
            span.__enter__()
        try:
            with request_context(
                method=event["method"],
                path=path,
                route=event["route"],
                scheme=str(environ.get("wsgi.url_scheme") or "http"),
                query=details.get("query", ""),
                headers=details.get("headers", {}),
                client_ip=details.get("client_ip", ""),
                body_length=(details.get("body") or {}).get("length", 0),
                body_type=(details.get("body") or {}).get("content_type", ""),
            ), isolation(
                request_id=request_id,
                http_method=event["method"],
                http_path=path,
            ):
                try:
                    return self._app(environ, capture_start_response)
                except BaseException as exc:
                    if not _is_captured(exc):
                        _capture(exc, event, span)
                    raise
        finally:
            event["status"] = status_holder["status"]
            event["route"] = _route_from_environ(environ, event["route"])
            _ROUTE_OVERRIDE.reset(route_token)
            if span is not None:
                if event["route"] and event["route"] != started_route:
                    span.set_attribute("http.route", event["route"])
                    span.name = f"{event['method']} {event['route']}".strip()
                span.set_attribute("http.status_code", event["status"])
                if event["status"] >= 500:
                    span.set_status("error", f"HTTP {event['status']}")
                elif event["status"]:
                    span.set_status("ok")
            _finish(event, span, started, self._handler, self._slow_ms, self._auto)


class ASGIMiddleware:
    def __init__(
        self,
        app: Callable[..., Awaitable[Any]],
        handler: Optional[Callable[[dict[str, Any]], None]] = None,
        framework: str = "asgi",
        tracing: Optional[bool] = None,
        slow_ms: float = _DEFAULT_SLOW_MS,
        auto: bool = False,
    ) -> None:
        self._app = app
        self._handler = handler
        self._auto = auto
        self._framework = framework
        self._tracing = tracing
        self._slow_ms = max(0.0, float(slow_ms))
        with contextlib.suppress(Exception):
            object.__setattr__(app, _MIDDLEWARE_WRAPPED_ATTRIBUTE, True)
        if not auto:
            with contextlib.suppress(Exception):
                object.__setattr__(app, "_strelton_skip_auto", True)

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        scope_type = scope.get("type")
        if scope_type == "http":
            return await self._http(scope, receive, send)
        if scope_type == "websocket":
            return await self._websocket(scope, receive, send)
        if scope_type == "lifespan":
            return await self._lifespan(scope, receive, send)
        return await self._app(scope, receive, send)

    async def _http(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        started = time.perf_counter()
        headers = _asgi_trace_headers(scope)
        request_id = _request_id(headers)
        status_holder = {"status": 0}

        async def capture_send(message: dict[str, Any]) -> Any:
            if message.get("type") == "http.response.start":
                status_holder["status"] = int(message.get("status", 0))
                message["headers"] = _append_header(
                    list(message.get("headers") or []),
                    b"x-request-id",
                    request_id.encode("latin-1", "replace"),
                )
            return await send(message)

        path = str(scope.get("path", ""))
        details = _request_details(
            query=scope.get("query_string", ""),
            headers=headers,
            client_ip=_asgi_client_ip(scope, headers),
            body_length=headers.get("content-length", 0),
            body_type=headers.get("content-type", ""),
        )
        event: dict[str, Any] = {
            "type": "request",
            "framework": self._framework,
            "request_id": request_id,
            "correlation_id": request_id,
            "method": scope.get("method", ""),
            "path": path,
            "route": _route_from_scope(scope, path),
            "status": 0,
            "duration_ms": 0.0,
            "slow": False,
            "threshold_ms": self._slow_ms,
            **details,
        }
        use_tracing = tracing_enabled() if self._tracing is None else self._tracing
        span = None
        if use_tracing:
            attributes = _asgi_span_attributes(scope, path)
            attributes["http.route"] = event["route"]
            span = start_transaction(
                f"{event['method']} {event['route']}",
                op="http.server",
                attributes=attributes,
                trace_context=continue_trace(headers),
            )
            span.__enter__()
        try:
            with request_context(
                method=event["method"],
                path=path,
                route=event["route"],
                scheme=str(scope.get("scheme") or "http"),
                query=details.get("query", ""),
                headers=details.get("headers", {}),
                client_ip=details.get("client_ip", ""),
                body_length=(details.get("body") or {}).get("length", 0),
                body_type=(details.get("body") or {}).get("content_type", ""),
            ), isolation(
                request_id=request_id,
                http_method=event["method"],
                http_path=path,
            ):
                try:
                    return await self._app(scope, receive, capture_send)
                except BaseException as exc:
                    _refresh_route(event, scope, span)
                    if not _is_captured(exc):
                        _capture(exc, event, span)
                    raise
        finally:
            event["status"] = status_holder["status"]
            event["route"] = _route_from_scope(scope, event["route"])
            if span is not None:
                span.set_attribute("http.status_code", event["status"])
                if event["status"] >= 500:
                    span.set_status("error", f"HTTP {event['status']}")
                elif event["status"]:
                    span.set_status("ok")
            _finish(event, span, started, self._handler, self._slow_ms, self._auto)

    async def _websocket(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        started = time.perf_counter()
        headers = _asgi_trace_headers(scope)
        request_id = _request_id(headers)
        status_holder = {"status": 0}

        async def capture_send(message: dict[str, Any]) -> Any:
            if message.get("type") == "websocket.close":
                status_holder["status"] = int(message.get("code", 1000) or 1000)
            return await send(message)

        path = str(scope.get("path", ""))
        details = _request_details(
            query=scope.get("query_string", ""),
            headers=headers,
            client_ip=_asgi_client_ip(scope, headers),
        )
        event: dict[str, Any] = {
            "type": "websocket",
            "framework": self._framework,
            "request_id": request_id,
            "correlation_id": request_id,
            "method": "WEBSOCKET",
            "path": path,
            "route": _route_from_scope(scope, path),
            "status": 0,
            "duration_ms": 0.0,
            "slow": False,
            "threshold_ms": self._slow_ms,
            **details,
        }
        use_tracing = tracing_enabled() if self._tracing is None else self._tracing
        span = None
        if use_tracing:
            span = start_transaction(
                f"WEBSOCKET {event['route']}",
                op="websocket.server",
                attributes=_asgi_span_attributes(scope, path),
                trace_context=continue_trace(headers),
            )
            span.__enter__()
        try:
            with request_context(
                method="WEBSOCKET",
                path=path,
                route=event["route"],
                query=details.get("query", ""),
                headers=details.get("headers", {}),
                client_ip=details.get("client_ip", ""),
            ), isolation(
                request_id=request_id,
                http_method="WEBSOCKET",
                http_path=path,
            ):
                try:
                    return await self._app(scope, receive, capture_send)
                except BaseException as exc:
                    if not _is_captured(exc):
                        _capture(exc, event, span)
                    raise
        finally:
            event["status"] = status_holder["status"]
            event["route"] = _route_from_scope(scope, event["route"])
            _finish(event, span, started, self._handler, self._slow_ms, self._auto)

    async def _lifespan(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[Any]],
        send: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> Any:
        started = time.perf_counter()
        phase = {"name": "startup"}
        status_holder = {"status": 0}
        answered = {"value": False}

        async def capture_receive() -> Any:
            message = await receive()
            if message.get("type") == "lifespan.shutdown":
                phase["name"] = "shutdown"
            return message

        async def capture_send(message: dict[str, Any]) -> Any:
            if message.get("type") in {
                "lifespan.startup.complete",
                "lifespan.startup.failed",
                "lifespan.shutdown.complete",
                "lifespan.shutdown.failed",
            }:
                answered["value"] = True
            if message.get("type") in {
                "lifespan.startup.complete",
                "lifespan.shutdown.complete",
            }:
                status_holder["status"] = 200
            elif message.get("type") in {
                "lifespan.startup.failed",
                "lifespan.shutdown.failed",
            }:
                status_holder["status"] = 500
            return await send(message)

        event: dict[str, Any] = {
            "type": "lifespan",
            "framework": self._framework,
            "phase": phase["name"],
            "status": 0,
            "duration_ms": 0.0,
        }
        from strelton._facade import _defer_close

        with _defer_close():
            try:
                return await self._app(scope, capture_receive, capture_send)
            except asyncio.CancelledError:
                raise
            except BaseException as exc:
                if answered["value"]:
                    _capture(exc, event, None)
                raise
            finally:
                event["phase"] = phase["name"]
                event["status"] = status_holder["status"]
                event["duration_ms"] = round(
                    (time.perf_counter() - started) * 1000.0, 3
                )
                if _should_emit(event, self._handler, self._auto):
                    _emit_event(self._handler, event)
                if phase["name"] == "shutdown":
                    with contextlib.suppress(Exception):
                        import strelton

                        strelton.flush(timeout=5.0)


def wsgi_middleware(
    app: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    framework: str = "wsgi",
    tracing: Optional[bool] = None,
    slow_ms: float = _DEFAULT_SLOW_MS,
) -> WSGIMiddleware:
    return WSGIMiddleware(
        app,
        handler=handler,
        framework=framework,
        tracing=tracing,
        slow_ms=slow_ms,
    )


def asgi_middleware(
    app: Callable[..., Awaitable[Any]],
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    framework: str = "asgi",
    tracing: Optional[bool] = None,
    slow_ms: float = _DEFAULT_SLOW_MS,
) -> ASGIMiddleware:
    return ASGIMiddleware(
        app,
        handler=handler,
        framework=framework,
        tracing=tracing,
        slow_ms=slow_ms,
    )


def capture_background(
    function: Optional[Callable[..., Any]] = None,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
) -> Any:
    def decorate(target: Callable[..., Any]) -> Callable[..., Any]:
        if inspect.iscoroutinefunction(target):

            @functools.wraps(target)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                try:
                    return await target(*args, **kwargs)
                except BaseException as exc:
                    if not _is_captured(exc):
                        event = _background_event(exc)
                        _mark_captured(exc)
                        _emit_background(event, handler)
                    raise

            return async_wrapper

        @functools.wraps(target)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return target(*args, **kwargs)
            except BaseException as exc:
                if not _is_captured(exc):
                    event = _background_event(exc)
                    _mark_captured(exc)
                    _emit_background(event, handler)
                raise

        return wrapper

    if function is None:
        return decorate
    return decorate(function)


__all__ = [
    "ASGIMiddleware",
    "WSGIMiddleware",
    "asgi_middleware",
    "capture_background",
    "current_request_context",
    "report_exception",
    "request_context",
    "wsgi_middleware",
]
