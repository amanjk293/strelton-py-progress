from __future__ import annotations

from . import Hub, Scope, configure_scope, pop_scope, push_scope

_CURRENT = Hub()


def get_current_hub() -> Hub:
    return _CURRENT


def get_current_scope() -> Scope:
    return _CURRENT.scope


__all__ = [
    "Hub",
    "configure_scope",
    "get_current_hub",
    "get_current_scope",
    "pop_scope",
    "push_scope",
]
