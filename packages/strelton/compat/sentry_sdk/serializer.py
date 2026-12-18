from __future__ import annotations

import json
from typing import Any


class Serializer:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.options = dict(kwargs)

    def serialize(self, value: Any) -> str:
        return json.dumps(value, default=str, separators=(",", ":"))

    def deserialize(self, value: str | bytes) -> Any:
        return json.loads(value)


__all__ = ["Serializer"]
