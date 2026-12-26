from __future__ import annotations

import socket
import sys
import threading
from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass(frozen=True)
class GreenRuntime:
    kind: str
    threads_green: bool
    sockets_green: bool

    @property
    def delivery_stalls_hub(self) -> bool:
        return self.threads_green and not self.sockets_green


def _eventlet_facts() -> Optional[GreenRuntime]:
    module = sys.modules.get("eventlet")
    patcher = getattr(module, "patcher", None) if module is not None else None
    probe = getattr(patcher, "is_monkey_patched", None)
    if not callable(probe):
        return None
    try:
        threads_green = bool(probe("thread"))
        sockets_green = bool(probe("socket"))
    except Exception:
        return None
    if not (threads_green or sockets_green):
        return None
    return GreenRuntime("eventlet", threads_green, sockets_green)


def _gevent_facts() -> Optional[GreenRuntime]:
    if sys.modules.get("gevent.monkey") is None and sys.modules.get("gevent") is None:
        return None
    threads_green = getattr(threading.Thread, "__module__", "").startswith("gevent")
    sockets_green = getattr(socket.socket, "__module__", "").startswith("gevent")
    if not (threads_green or sockets_green):
        return None
    return GreenRuntime("gevent", threads_green, sockets_green)


def green_runtime() -> Optional[GreenRuntime]:
    return _eventlet_facts() or _gevent_facts()


def green_runtime_facts() -> dict[str, Any]:
    found = green_runtime()
    return {
        "kind": found.kind if found is not None else None,
        "threads_green": found.threads_green if found is not None else False,
        "sockets_green": found.sockets_green if found is not None else False,
        "delivery_stalls_hub": found.delivery_stalls_hub if found is not None else False,
    }


def _eventlet_offload() -> Optional[Callable[[Callable[..., Any], tuple[Any, ...]], Any]]:
    module = sys.modules.get("eventlet.tpool")
    if module is None:
        try:
            import eventlet.tpool as eventlet_tpool
        except Exception:
            return None
        module = eventlet_tpool
    execute = getattr(module, "execute", None)
    if not callable(execute):
        return None
    return lambda fn, args: execute(fn, *args)


def _gevent_offload() -> Optional[Callable[[Callable[..., Any], tuple[Any, ...]], Any]]:
    try:
        from gevent import get_hub
    except Exception:
        return None
    try:
        pool = get_hub().threadpool
    except Exception:
        return None
    apply = getattr(pool, "apply", None)
    if not callable(apply):
        return None
    return lambda fn, args: apply(fn, args)


def blocking_runner() -> Optional[Callable[[Callable[..., Any], tuple[Any, ...]], Any]]:
    found = green_runtime()
    if found is None or not found.delivery_stalls_hub:
        return None
    if found.kind == "eventlet":
        return _eventlet_offload()
    return _gevent_offload()


def is_green_timeout(exc: BaseException) -> bool:
    kind = type(exc)
    module = kind.__module__ or ""
    return kind.__name__ == "Timeout" and module.split(".")[0] in {"eventlet", "gevent"}


def join_thread(thread: Any, timeout: Optional[float] = None) -> bool:
    try:
        thread.join(timeout)
    except BaseException as exc:
        if not is_green_timeout(exc):
            raise
    return not thread.is_alive()


__all__ = [
    "GreenRuntime",
    "blocking_runner",
    "green_runtime",
    "green_runtime_facts",
    "is_green_timeout",
    "join_thread",
]
