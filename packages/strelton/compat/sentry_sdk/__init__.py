from __future__ import annotations

import contextlib
import os
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Optional, cast

import strelton
from strelton.core.scopes import Scope as _Scope

from . import integrations


class Scope:
    def __init__(self, scope: _Scope) -> None:
        self._scope = scope

    def __getattr__(self, name: str) -> Any:
        return getattr(self._scope, name)

    def set_tag(self, key: str, value: Any) -> None:
        self._scope.set_tag(key, value)

    def set_tags(self, tags: Mapping[str, object]) -> None:
        self._scope.set_tags(tags)

    def set_context(self, key: str, value: Optional[dict[str, Any]]) -> None:
        self._scope.set_context(key, value)

    def set_extra(self, key: str, value: Any) -> None:
        self._scope.set_extra(key, value)

    def set_user(self, value: Optional[dict[str, Any]]) -> None:
        self._scope.set_user(value)

    def set_level(self, value: str) -> None:
        self._scope.set_level(value)

    def set_fingerprint(self, fingerprint: Optional[list[str]]) -> None:
        self._scope.set_fingerprint(fingerprint)

    def set_transaction_name(self, name: str, source: Optional[str] = None) -> None:
        self._scope.set_transaction_name(name, source)

    def set_http_status(self, status: int) -> None:
        self._scope.set_context("response", {"status_code": int(status)})

    def set_measurement(self, name: str, value: float, unit: str = "") -> None:
        self._scope.set_attribute(
            f"measurement.{name}",
            {"value": value, "unit": unit} if unit else value,
        )

    def add_attachment(self, attachment: Optional[dict[str, Any]] = None, **options: Any) -> None:
        self._scope.add_attachment(attachment, **options)

    def clear(self) -> None:
        self._scope.clear()


class Span:
    def __init__(self, span: Any) -> None:
        self._span = span

    def __getattr__(self, name: str) -> Any:
        return getattr(self._span, name)

    def __enter__(self) -> Span:
        self._span.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._span.__exit__(exc_type, exc, tb)

    def set_tag(self, key: str, value: Any) -> None:
        self._span.set_attribute(key, value)

    def set_data(self, key: str, value: Any) -> None:
        self._span.set_attribute(key, value)

    def set_status(self, status: str, message: str = "") -> None:
        self._span.set_status(status, message)

    def set_http_status(self, status: int) -> None:
        self._span.set_attribute("http.response.status_code", int(status))

    def set_measurement(self, name: str, value: float, unit: str = "") -> None:
        self._span.set_attribute(
            f"measurement.{name}",
            {"value": value, "unit": unit} if unit else value,
        )

    def start_child(self, op: str = "", description: str = "", **kwargs: Any) -> Span:
        return Span(
            strelton.start_span(
                description,
                op=op or "function",
                parent_span=self._span,
                **kwargs,
            )
        )

    def finish(self, end_timestamp: Optional[float] = None) -> None:
        self._span.finish(end_timestamp)

    def __repr__(self) -> str:
        return repr(self._span)


def _scope(value: Any) -> Optional[_Scope]:
    return value._scope if isinstance(value, Scope) else value


def init(dsn: Optional[str] = None, **options: Any) -> None:
    dsn = dsn or os.environ.get("SENTRY_DSN")
    mapped: dict[str, Any] = {}
    for key in (
        "environment",
        "release",
        "debug",
        "dry_run",
        "handler",
        "mode",
        "allowed_hosts",
        "remote_config",
        "profile",
        "strict",
        "sample_preset",
        "safe_mode",
        "sample_rate",
        "traces_sample_rate",
        "traces_sampler",
        "before_send",
        "before_breadcrumb",
        "before_send_transaction",
        "send_default_pii",
        "attach_stacktrace",
        "max_breadcrumbs",
        "default_integrations",
        "disabled_integrations",
        "auto_instrument",
        "profiles_sample_rate",
        "profiling",
        "server_name",
        "dist",
        "event_scrubber",
        "event_processors",
        "integrations",
        "dedupe_window",
        "dedupe_max_entries",
        "queue_dir",
        "timeout",
        "max_queue",
        "max_retries",
        "workers",
        "queue_encoding",
        "queue_compact_after",
        "queue_compact_min_bytes",
        "queue_wait_sample_limit",
        "envelope_type",
    ):
        if key in options:
            mapped[key] = options[key]
    if "environment" not in mapped and os.environ.get("SENTRY_ENVIRONMENT"):
        mapped["environment"] = os.environ["SENTRY_ENVIRONMENT"]
    if "release" not in mapped and os.environ.get("SENTRY_RELEASE"):
        mapped["release"] = os.environ["SENTRY_RELEASE"]
    mapped.setdefault("envelope_type", "application/x-sentry-envelope")
    if options.get("include_local_variables") or options.get("include_source_context"):
        mapped.setdefault("profile", "recommended")
    if options.get("enable_tracing") is not None:
        mapped["tracing"] = bool(options["enable_tracing"])
    if options.get("traces_sample_rate") is not None:
        mapped["tracing"] = True
    strelton.init(dsn, **mapped)


def capture_exception(exc: Any = None, scope: Any = None, **kwargs: Any) -> Optional[str]:
    return strelton.capture_exception(exc, scope=_scope(scope), **kwargs)


def capture_message(
    message: str,
    level: Optional[str] = None,
    scope: Any = None,
    **kwargs: Any,
) -> Optional[str]:
    return strelton.capture_message(message, level, scope=_scope(scope), **kwargs)


def capture_event(
    event: dict[str, Any],
    hint: Optional[dict[str, Any]] = None,
    scope: Any = None,
    **kwargs: Any,
) -> Optional[str]:
    return strelton.capture_event(event, hint, scope=_scope(scope), **kwargs)


def add_breadcrumb(crumb: Any = None, **kwargs: Any) -> None:
    if isinstance(crumb, dict):
        strelton.add_breadcrumb(crumb=crumb, **kwargs)
    elif crumb is not None:
        strelton.add_breadcrumb(message=crumb, **kwargs)
    else:
        strelton.add_breadcrumb(**kwargs)


def configure_scope(callback: Optional[Callable[[Scope], None]] = None, **values: Any) -> Any:
    if callback is None:
        return _scope_context(values)
    strelton.configure_scope(lambda scope: callback(Scope(scope)), **values)
    return None


@contextlib.contextmanager
def _scope_context(values: dict[str, Any]) -> Iterator[Scope]:
    with strelton.configure_scope(**values) as scope:
        yield Scope(scope)


@contextlib.contextmanager
def new_scope(**values: Any) -> Iterator[Scope]:
    with strelton.new_scope(**values) as scope:
        yield Scope(scope)


@contextlib.contextmanager
def push_scope() -> Iterator[Scope]:
    with strelton.new_scope() as scope:
        yield Scope(scope)


def pop_scope() -> None:
    return None


def get_current_scope() -> Scope:
    return Scope(strelton.get_current_scope())


def get_global_scope() -> Scope:
    return Scope(strelton.get_global_scope())


def get_isolation_scope() -> Scope:
    return Scope(strelton.get_isolation_scope())


def set_tag(key: str, value: Any) -> None:
    strelton.set_tag(key, value)


def set_tags(tags: Mapping[str, object]) -> None:
    strelton.set_tags(dict(tags))


def set_context(key: str, value: dict[str, Any]) -> None:
    strelton.set_context(key, value)


def set_extra(key: str, value: Any) -> None:
    strelton.set_extra(key, value)


def set_user(value: Optional[dict[str, Any]]) -> None:
    strelton.set_user(value)


def set_level(value: str) -> None:
    strelton.set_level(value)


def set_transaction_name(name: str, source: Optional[str] = None) -> None:
    strelton.set_transaction_name(name, source)


def set_measurement(name: str, value: float, unit: str = "") -> None:
    strelton.set_attribute(
        f"measurement.{name}",
        {"value": value, "unit": unit} if unit else value,
    )


def set_http_status(status: int) -> None:
    strelton.set_context("response", {"status_code": int(status)})


def start_span(op: str = "function", description: str = "", **kwargs: Any) -> Span:
    return Span(strelton.start_span(description, op=op, **kwargs))


def start_transaction(transaction: str = "", op: str = "http.server", **kwargs: Any) -> Span:
    name = kwargs.pop("name", transaction)
    return Span(strelton.start_transaction(name, op=op, **kwargs))


def continue_trace(headers: Mapping[str, Any], **kwargs: Any) -> Any:
    return strelton.continue_trace(headers)


def flush(
    timeout: Optional[float] = None,
    callback: Optional[Callable[[bool], None]] = None,
) -> bool:
    result = strelton.flush(timeout)
    if callback is not None:
        callback(result)
    return result


def close(timeout: Optional[float] = 5.0) -> None:
    strelton.close(timeout)


def last_event_id() -> Optional[str]:
    return cast(Optional[str], strelton.last_event_id())


def is_initialized() -> bool:
    return strelton.is_initialized()


def capture_checkin(
    monitor_slug: Optional[str] = None,
    check_in_id: Optional[str] = None,
    status: str = "in_progress",
    **kwargs: Any,
) -> Optional[str]:
    return strelton.capture_checkin(monitor_slug, check_in_id, status, **kwargs)


class Hub:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.scope = get_current_scope()

    def capture_exception(self, exc: Any = None, **kwargs: Any) -> Optional[str]:
        return capture_exception(exc, **kwargs)

    def capture_message(
        self,
        message: str,
        level: Optional[str] = None,
        **kwargs: Any,
    ) -> Optional[str]:
        return capture_message(message, level, **kwargs)

    def capture_event(self, event: dict[str, Any], **kwargs: Any) -> Optional[str]:
        return capture_event(event, **kwargs)

    def add_breadcrumb(self, crumb: Any = None, **kwargs: Any) -> None:
        add_breadcrumb(crumb, **kwargs)

    def flush(
        self,
        timeout: Optional[float] = None,
        callback: Optional[Callable[[bool], None]] = None,
    ) -> bool:
        return flush(timeout, callback)

    def close(self, timeout: Optional[float] = 5.0) -> None:
        close(timeout)

    def start_span(self, **kwargs: Any) -> Span:
        return start_span(**kwargs)

    def start_transaction(self, **kwargs: Any) -> Span:
        return start_transaction(**kwargs)


def __getattr__(name: str) -> Any:
    if name in {
        "api",
        "client",
        "consts",
        "crons",
        "envelope",
        "hub",
        "metrics",
        "monitor",
        "profiler",
        "scope",
        "serializer",
        "spotlight",
        "tracing",
        "transport",
        "types",
        "utils",
    }:
        import importlib

        module = importlib.import_module(f".{name}", __name__)
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Hub",
    "Scope",
    "Span",
    "add_breadcrumb",
    "capture_checkin",
    "capture_event",
    "capture_exception",
    "capture_message",
    "close",
    "configure_scope",
    "continue_trace",
    "flush",
    "get_current_scope",
    "get_global_scope",
    "get_isolation_scope",
    "init",
    "integrations",
    "is_initialized",
    "last_event_id",
    "new_scope",
    "pop_scope",
    "push_scope",
    "set_context",
    "set_extra",
    "set_http_status",
    "set_level",
    "set_measurement",
    "set_tag",
    "set_tags",
    "set_transaction_name",
    "set_user",
    "start_span",
    "start_transaction",
]
