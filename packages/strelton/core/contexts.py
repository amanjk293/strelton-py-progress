
from __future__ import annotations

import os
import platform
import sys
from functools import lru_cache
from typing import Any


def runtime_context() -> dict[str, Any]:
    return {
        "name": (
            "cpython"
            if platform.python_implementation() == "CPython"
            else platform.python_implementation().lower()
        ),
        "version": platform.python_version(),
        "build": sys.version,
        "implementation": platform.python_implementation(),
        "compiler": platform.python_compiler(),
    }


def os_context() -> dict[str, Any]:
    return {
        "name": platform.system().lower() or os.name,
        "version": platform.release(),
        "kernel_version": platform.version(),
        "build": platform.machine(),
    }


def device_context() -> dict[str, Any]:
    data: dict[str, Any] = {
        "family": "server",
        "arch": platform.machine(),
        "processor_count": os.cpu_count() or 1,
    }
    for name, key in (("HOSTNAME", "name"), ("KUBERNETES_SERVICE_HOST", "kubernetes")):
        if os.environ.get(name):
            data[key] = os.environ[name]
    for path, key in (
        ("/sys/fs/cgroup/memory.max", "memory_limit_bytes"),
        ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "memory_limit_bytes"),
    ):
        try:
            with open(path, encoding="ascii") as handle:
                value = handle.read().strip()
            if value.isdigit() and int(value) < 1 << 60:
                data.setdefault(key, int(value))
        except OSError:
            continue
    return data


@lru_cache(maxsize=1)
def _default_contexts_cached() -> dict[str, dict[str, Any]]:
    return {
        "runtime": runtime_context(),
        "os": os_context(),
        "device": device_context(),
    }


def default_contexts() -> dict[str, Any]:
    cached = _default_contexts_cached()
    return {key: dict(value) for key, value in cached.items()}


__all__ = ["default_contexts", "device_context", "os_context", "runtime_context"]
