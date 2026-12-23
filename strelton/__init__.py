"""Strelton - a Python error-monitoring SDK.

Public surface::

    import strelton
    strelton.init(transport=strelton.MemoryTransport())
    try:
        ...
    except Exception:
        strelton.capture_exception()

Design goals that differ from sentry-sdk: real function names (never
[Filtered]), correct handled flags, source lines on by default, and no
duplicated request fields.
"""
from __future__ import annotations

import atexit
import sys
from typing import Any, Dict, Optional

from ._version import VERSION
from .client import Client
from .scope import Scope
from .transport import (
    FileTransport,
    FunctionTransport,
    HttpTransport,
    MemoryTransport,
    NullTransport,
    Transport,
)
from . import integrations

__version__ = VERSION

_client: Optional[Client] = None
_excepthook_installed = False


def init(transport: Optional[Transport] = None, **options: Any) -> Client:
    """Create and install the global client. Returns it."""
    global _client
    if transport is None:
        transport = MemoryTransport()
    client = Client(transport=transport, **options)
    _client = client
    if options.get("install_excepthook", True):
        _install_excepthook()
    return client


def get_client() -> Optional[Client]:
    return _client


def set_client(client: Optional[Client]) -> None:
    global _client
    _client = client


def _install_excepthook() -> None:
    global _excepthook_installed
    if _excepthook_installed:
        return
    _excepthook_installed = True
    previous = sys.excepthook

    def _hook(exc_type, exc, tb):
        client = _client
        if client is not None:
            try:
                client.capture_exception(exc, handled=False)
            except Exception:
                pass
        previous(exc_type, exc, tb)

    sys.excepthook = _hook


def capture_exception(exc: Optional[BaseException] = None, **kwargs: Any) -> Optional[str]:
    client = _client
    if client is None:
        return None
    if exc is None:
        exc = sys.exc_info()[1]
    if exc is None:
        return None
    return client.capture_exception(exc, **kwargs)


def capture_message(message: str, **kwargs: Any) -> Optional[str]:
    client = _client
    if client is None:
        return None
    return client.capture_message(message, **kwargs)


def push_scope() -> Any:
    client = _client
    if client is None:
        import contextlib
        return contextlib.nullcontext()
    return client.push_scope()


def configure_scope() -> Scope:
    client = _client
    if client is None:
        client = init()
    return client.scope


def set_user(user: Dict[str, Any]) -> None:
    if _client:
        _client.scope.set_user(user)


def set_tag(key: str, value: Any) -> None:
    if _client:
        _client.scope.set_tag(key, value)


def set_extra(key: str, value: Any) -> None:
    if _client:
        _client.scope.set_extra(key, value)


def set_context(key: str, value: Dict[str, Any]) -> None:
    if _client:
        _client.scope.set_context(key, value)


def add_breadcrumb(**crumb: Any) -> None:
    if _client:
        _client.scope.add_breadcrumb(**crumb)


def flush(timeout: Optional[float] = None) -> None:
    if _client:
        _client.flush(timeout)


def close(timeout: Optional[float] = None) -> None:
    if _client:
        _client.close(timeout)


@atexit.register
def _at_exit() -> None:
    if _client is not None:
        try:
            _client.flush(2.0)
        except Exception:
            pass


__all__ = [
    "init", "get_client", "set_client", "capture_exception", "capture_message",
    "push_scope", "configure_scope", "set_user", "set_tag", "set_extra",
    "set_context", "add_breadcrumb", "flush", "close",
    "Client", "Scope", "Transport", "MemoryTransport", "NullTransport",
    "FileTransport", "FunctionTransport", "HttpTransport", "integrations",
    "__version__",
]
