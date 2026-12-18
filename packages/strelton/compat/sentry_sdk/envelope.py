from __future__ import annotations

from typing import Any, Optional


class Envelope:
    def __init__(
        self,
        headers: Optional[dict[str, Any]] = None,
        items: Optional[list[Any]] = None,
    ) -> None:
        self.headers = dict(headers or {})
        self.items = list(items or [])

    def add_item(self, item: Any) -> None:
        self.items.append(item)

    def serialize(self) -> bytes:
        import json

        header = json.dumps(self.headers, separators=(",", ":")).encode("utf-8")
        body = json.dumps(self.items, separators=(",", ":"), default=str).encode("utf-8")
        return header + b"\n" + body + b"\n"


__all__ = ["Envelope"]
