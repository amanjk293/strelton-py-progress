from typing import Any

from strelton import crons as _crons


def __getattr__(name: str) -> Any:
    return getattr(_crons, name)
