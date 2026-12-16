
from __future__ import annotations

import types
import urllib.parse
from collections.abc import Iterator
from typing import Any, Callable, Optional, cast

import strelton as _sdk

__version__ = _sdk.__version__

_UNSUPPORTED_OPTIONS = {
    "auto_session_tracking",
    "enable_logs",
    "ignore_errors",
    "instrumenter",
    "max_request_body_size",
    "request_bodies",
    "send_client_reports",
    "server_name",
    "spotlight",
    "trace_propagation_targets",
}
_OPTION_ALIASES = {
    "auto_enabling_integrations": "default_integrations",
    "enable_tracing": "tracing",
    "profiles_sample_rate": "profiles_sample_rate",
    "sample_rate": "sample_rate",
    "traces_sample_rate": "traces_sample_rate",
    "send_default_pii": "send_default_pii",
    "attach_stacktrace": "attach_stacktrace",
    "before_send": "before_send",
    "before_breadcrumb": "before_breadcrumb",
    "before_send_transaction": "before_send_transaction",
    "with_locals": "profile",
    "max_breadcrumbs": "max_breadcrumbs",
    "environment": "environment",
    "release": "release",
    "debug": "debug",
    "dry_run": "dry_run",
    "handler": "handler",
    "mode": "mode",
    "tracing": "tracing",
    "allowed_hosts": "allowed_hosts",
    "remote_config": "remote_config",
    "strict": "strict",
    "traces_sampler": "traces_sampler",
    "dist": "dist",
    "integrations": "integrations",
    "disabled_integrations": "disabled_integrations",
}


def init(*args: Any, **options: Any) -> bool:
    dsn = options.pop("dsn", None)
    if args:
        dsn = args[0]
    unknown = [
        key
        for key in options
        if key not in _OPTION_ALIASES and key not in _UNSUPPORTED_OPTIONS
    ]
    mapped = {
        _OPTION_ALIASES[key]: value
        for key, value in options.items()
        if key in _OPTION_ALIASES
    }
    if mapped.get("profile") is True:
        mapped["profile"] = "recommended"
    elif mapped.get("profile") is False:
        mapped.pop("profile", None)
    if dsn and "allowed_hosts" not in mapped:
        host = urllib.parse.urlsplit(str(dsn)).hostname
        if host:
            mapped["allowed_hosts"] = (host,)
    globals()["_ignored_options"] = unknown
    return _sdk.init(dsn=dsn, **mapped)


def capture_event(
    event: dict[str, Any],
    hint: Optional[dict[str, Any]] = None,
    **kwargs: Any,
) -> Optional[str]:
    return _sdk.capture_event(event, hint, **kwargs)


def capture_exception(error: Optional[BaseException] = None, **kwargs: Any) -> Optional[str]:
    return _sdk.capture_exception(error, **kwargs)


def capture_message(message: Any, level: Optional[str] = None, **kwargs: Any) -> Optional[str]:
    return _sdk.capture_message(message, level, **kwargs)


def add_attachment(*args: Any, **kwargs: Any) -> Any:
    return _sdk.add_attachment(*args, **kwargs)


def add_breadcrumb(
    crumb: Optional[dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    if crumb is not None:
        return _sdk.add_breadcrumb(crumb=crumb, **kwargs)
    return _sdk.add_breadcrumb(**kwargs)


def configure_scope(
    callback: Optional[Callable[[Any], None]] = None,
    **values: Any,
) -> Any:
    return _sdk.configure_scope(callback, **values)


def new_scope(**values: Any) -> Iterator[Any]:
    return cast(Iterator[Any], _sdk.new_scope(**values))


def push_scope(callback: Optional[Callable[[Any], None]] = None) -> Any:
    return _sdk.new_scope()


def pop_scope() -> None:
    return None


def set_tag(key: str, value: Any) -> None:
    _sdk.set_tag(key, value)


def set_tags(tags: dict[str, Any]) -> None:
    _sdk.set_tags(tags)


def set_user(value: Optional[dict[str, Any]]) -> None:
    _sdk.set_user(value)


def set_context(key: str, value: dict[str, Any]) -> None:
    _sdk.set_context(key, value)


def set_extra(key: str, value: Any) -> None:
    _sdk.set_extra(key, value)


def set_level(level: str) -> None:
    _sdk.set_level(level)


def set_transaction_name(name: str) -> None:
    _sdk.set_transaction_name(name)


def start_transaction(*args: Any, **kwargs: Any) -> Any:
    return _sdk.start_transaction(*args, **kwargs)


def start_span(*args: Any, **kwargs: Any) -> Any:
    return _sdk.start_span(*args, **kwargs)


def get_current_span() -> Any:
    return _sdk.get_current_span()


def flush(
    timeout: Optional[float] = None,
    callback: Optional[Callable[[bool, float], None]] = None,
) -> bool:
    result = _sdk.flush(timeout)
    if callback is not None:
        callback(result, 0.0)
    return result


def close(timeout: Optional[float] = None) -> None:
    _sdk.close(timeout)


def is_initialized() -> bool:
    return _sdk.is_initialized()


def last_event_id() -> Optional[str]:
    return cast(Optional[str], _sdk.last_event_id())


class Hub:
    current: Optional[Hub] = None

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.scope = _sdk.get_current_scope()

    @classmethod
    def current_hub(cls) -> Hub:
        if cls.current is None:
            cls.current = cls()
        return cls.current

    def capture_exception(
        self, error: Optional[BaseException] = None, **kwargs: Any
    ) -> Optional[str]:
        return capture_exception(error, **kwargs)

    def capture_message(
        self, message: Any, level: Optional[str] = None, **kwargs: Any
    ) -> Optional[str]:
        return capture_message(message, level, **kwargs)

    def add_breadcrumb(
        self, crumb: Optional[dict[str, Any]] = None, **kwargs: Any
    ) -> bool:
        return add_breadcrumb(crumb, **kwargs)

    def configure_scope(
        self, callback: Optional[Callable[[Any], None]] = None, **values: Any
    ) -> Any:
        return configure_scope(callback, **values)

    def flush(
        self,
        timeout: Optional[float] = None,
        callback: Optional[Callable[[bool, float], None]] = None,
    ) -> bool:
        return flush(timeout, callback)


Hub.current = Hub()


def __getattr__(name: str) -> Any:
    if name.endswith("Integration"):
        return _Integration
    raise AttributeError(name)


class _Integration:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs


class _IntegrationsNamespace(types.ModuleType):
    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return types.SimpleNamespace(
            **{f"{name.title().replace('_', '')}Integration": _Integration}
        )


integrations = _IntegrationsNamespace("strelton.compat.sentry_sdk.integrations")
object.__setattr__(integrations, "Integrations", _Integration)


__all__ = [
    "Hub",
    "add_attachment",
    "add_breadcrumb",
    "capture_event",
    "capture_exception",
    "capture_message",
    "close",
    "configure_scope",
    "flush",
    "get_current_span",
    "init",
    "integrations",
    "is_initialized",
    "last_event_id",
    "new_scope",
    "pop_scope",
    "push_scope",
    "set_context",
    "set_extra",
    "set_level",
    "set_tag",
    "set_tags",
    "set_transaction_name",
    "set_user",
    "start_span",
    "start_transaction",
]
