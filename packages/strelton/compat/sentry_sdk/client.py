from __future__ import annotations

from typing import Any, Optional

import strelton


class Client:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.options = dict(kwargs)

    def capture_event(self, event: dict[str, Any], **kwargs: Any) -> Optional[str]:
        return strelton.capture_event(event, **kwargs)

    def flush(self, timeout: Optional[float] = None, callback: Any = None) -> bool:
        result = strelton.flush(timeout)
        if callback is not None:
            callback(result)
        return result

    def close(self, timeout: Optional[float] = 5.0) -> None:
        strelton.close(timeout)


__all__ = ["Client"]
