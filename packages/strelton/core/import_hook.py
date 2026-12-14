from __future__ import annotations

import builtins
import threading
from collections.abc import Callable
from typing import Any, cast

_lock = threading.Lock()
_callbacks: list[Callable[[str], None]] = []
_installed = False
_local = threading.local()


def register_import_callback(callback: Callable[[str], None]) -> None:
    global _installed
    with _lock:
        if callback not in _callbacks:
            _callbacks.append(callback)
        if _installed:
            return
        _installed = True
        original = builtins.__import__

    def instrumenting_import(
        name: str,
        globals_: dict[str, Any] | None = None,
        locals_: dict[str, Any] | None = None,
        fromlist: tuple[str, ...] = (),
        level: int = 0,
    ) -> Any:
        module = original(name, globals_, locals_, fromlist, level)
        if getattr(_local, "running", False):
            return module
        _local.running = True
        try:
            with _lock:
                callbacks = tuple(_callbacks)
            for callback in callbacks:
                try:
                    callback(name)
                except Exception:
                    continue
        finally:
            _local.running = False
        return module

    builtins.__import__ = cast(Any, instrumenting_import)


__all__ = ["register_import_callback"]
