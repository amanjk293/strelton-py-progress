from typing import Any

from strelton import metrics as _metrics


def __getattr__(name: str) -> Any:
    return getattr(_metrics, name)
