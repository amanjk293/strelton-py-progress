from __future__ import annotations

import contextlib
from typing import Any, Callable

__all__ = ["HandlerRegistry"]

_Payload = dict[str, Any]
_Handler = Callable[[_Payload], Any]


class HandlerRegistry:
    def __init__(self) -> None:
        self._by_key: dict[str, list[_Handler]] = {}
        self._dispatchers: dict[str, _Handler] = {}

    def register(self, key: str, handler: _Handler | None) -> None:
        if handler is None:
            return
        bucket = self._by_key.setdefault(key, [])
        if not any(existing is handler or existing == handler for existing in bucket):
            bucket.append(handler)

    def dispatcher(self, key: str) -> _Handler:
        existing = self._dispatchers.get(key)
        if existing is not None:
            return existing

        def dispatch(payload: _Payload) -> None:
            for handler in tuple(self._by_key.get(key, ())):
                with contextlib.suppress(Exception):
                    handler(payload)

        self._dispatchers[key] = dispatch
        return dispatch

    def handlers(self, key: str) -> tuple[_Handler, ...]:
        return tuple(self._by_key.get(key, ()))

    def clear(self) -> None:
        self._by_key.clear()
