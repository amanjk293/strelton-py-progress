from __future__ import annotations

import socket
import sys
import threading
from dataclasses import dataclass
from typing import Any, Optional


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


__all__ = [
    "GreenRuntime",
    "green_runtime",
    "green_runtime_facts",
]
