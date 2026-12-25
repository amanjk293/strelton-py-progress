
from __future__ import annotations

import contextlib
import sys
from collections.abc import Iterator
from typing import Any


@contextlib.contextmanager
def disabled_query_redaction() -> Iterator[None]:
    from strelton.integrations import web

    real = web._scrub_query

    def unredacted(value: Any) -> str:
        if isinstance(value, dict):
            return str(value)
        return real(value)

    web._scrub_query = unredacted
    try:
        yield
    finally:
        web._scrub_query = real


def main(argv: list[str]) -> int:
    _, _, framework = (argv + ["", "", "blacksheep"])[:3]
    with disabled_query_redaction():
        from benchmarks.arena.apps import parity_app

        import os

        os.environ.setdefault("ARENA_FRAMEWORK", framework)
        return parity_app.main(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
