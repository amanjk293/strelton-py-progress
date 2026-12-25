from __future__ import annotations

import importlib
from typing import Any

_EXPORT_MODULES = {
    "remote_profile": (
        "RemoteProfileRequest",
        "RemoteProfileResult",
        "RemoteProfileSample",
        "RemoteProfiler",
        "remote_profile_event",
    ),
    "session_replay": (
        "ReplayRecorder",
    ),
}

_EXPORTS = {name: module for module, group in _EXPORT_MODULES.items() for name in group}

__all__ = [
    "RemoteProfileRequest",
    "RemoteProfileResult",
    "RemoteProfileSample",
    "RemoteProfiler",
    "ReplayRecorder",
    "remote_profile_event",
]


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f".{module}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
