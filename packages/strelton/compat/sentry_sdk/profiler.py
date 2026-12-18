from typing import Any

from strelton import profiler as _profiler


def __getattr__(name: str) -> Any:
    return getattr(_profiler, name)
