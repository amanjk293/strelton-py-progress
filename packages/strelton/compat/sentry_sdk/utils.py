from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any


@contextlib.contextmanager
def capture_internal_exceptions() -> Iterator[None]:
    try:
        yield
    except Exception:
        return


def safe_repr(value: Any, max_length: int = 1024) -> str:
    try:
        text = repr(value)
    except Exception:
        text = f"<unrepresentable {type(value).__name__}>"
    return text[:max_length]


__all__ = ["capture_internal_exceptions", "safe_repr"]
