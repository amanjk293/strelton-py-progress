
from __future__ import annotations

from collections.abc import Iterable
from importlib import metadata
from typing import Any

GROUP = "strelton.plugins"


def discover(group: str = GROUP) -> dict[str, Any]:
    plugins: dict[str, Any] = {}
    for entry in metadata.entry_points(group=group):
        try:
            plugins[entry.name] = entry.load()
        except Exception:
            continue
    return plugins


def load_plugins(plugins: Iterable[Any] | None = None) -> list[Any]:
    loaded = []
    for value in (discover().values() if plugins is None else plugins):
        factory = value
        if isinstance(value, type):
            try:
                value = value()
            except Exception:
                continue
        install = getattr(value, "install", None) or getattr(factory, "install", None)
        if callable(install):
            try:
                install()
            except Exception:
                continue
        loaded.append(value)
    return loaded


__all__ = ["GROUP", "discover", "load_plugins"]
