
from __future__ import annotations

import json
from typing import Any, cast

try:
    import orjson as _orjson
except Exception:
    _orjson = None

ACCELERATED = _orjson is not None


def dumps(value: Any, **_kwargs: Any) -> str:
    if _orjson is not None:
        return cast(str, _orjson.dumps(value).decode("utf-8"))
    return json.dumps(value, separators=(",", ":"), default=str)


def dumps_bytes(value: Any, **_kwargs: Any) -> bytes:
    if _orjson is not None:
        return cast(bytes, _orjson.dumps(value))
    return json.dumps(value, separators=(",", ":"), default=str).encode("utf-8")


def loads(value: str | bytes) -> Any:
    if _orjson is not None:
        return _orjson.loads(value)
    return json.loads(value)

__all__ = ['ACCELERATED', 'dumps', 'dumps_bytes', 'loads']
