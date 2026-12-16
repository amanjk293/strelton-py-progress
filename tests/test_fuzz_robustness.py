from __future__ import annotations

import contextlib
import random
import string

from strelton.core.connection import parse_connection
from strelton.core.safe_value import sanitize

_ALPHABET = string.printable + "\x00\xff"


def test_random_dsn_strings_never_crash_unexpectedly():
    rng = random.Random(20261213)
    for _ in range(2000):
        candidate = "".join(rng.choice(_ALPHABET) for _ in range(rng.randrange(0, 80)))
        with contextlib.suppress(ValueError, TypeError):
            parse_connection(candidate)


def test_random_nested_values_are_sanitised():
    rng = random.Random(7)

    def value(depth: int):
        if depth <= 0:
            return rng.choice(
                [None, True, False, rng.randrange(-10**6, 10**6), "x" * rng.randrange(50)]
            )
        kind = rng.randrange(4)
        if kind == 0:
            return [value(depth - 1) for _ in range(rng.randrange(5))]
        if kind == 1:
            return {f"k{index}": value(depth - 1) for index in range(rng.randrange(5))}
        if kind == 2:
            return ("tuple", value(depth - 1))
        return value(0)

    for _ in range(500):
        sanitized = sanitize(value(3))
        assert isinstance(sanitized, (dict, list, str, int, float, bool, type(None)))
