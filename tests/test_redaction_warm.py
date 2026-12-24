"""init() warms the structural-secret regex off the caller's thread.

Compiling that pattern costs a couple of milliseconds of GIL. Paying it inside
init is fine; paying it on first delivery is not, because it stalls whichever
capture is in flight (it showed up as a 10 ms capture p99).
"""

import threading
import time

import strelton
from strelton.core import redaction


def _wait_for_compile(deadline_seconds: float = 2.0) -> bool:
    deadline = time.monotonic() + deadline_seconds
    while time.monotonic() < deadline:
        if redaction._STRUCTURAL_SECRET is not None:
            return True
        time.sleep(0.01)
    return redaction._STRUCTURAL_SECRET is not None


def test_init_compiles_the_structural_secret_without_blocking_capture():
    redaction._STRUCTURAL_SECRET = None
    redaction._WARMED = False

    started = time.perf_counter()
    strelton.init(dsn="http://pub@strelton.invalid/1", dry_run=True)
    init_ms = (time.perf_counter() - started) * 1000
    try:
        assert _wait_for_compile()
        assert init_ms < 500
    finally:
        strelton.close(0.1)


def test_warm_runs_at_most_once():
    redaction._WARMED = False
    before = sum(
        1 for thread in threading.enumerate() if thread.name == "strelton-redaction-warm"
    )

    redaction.warm_structural_secret()
    redaction.warm_structural_secret()
    redaction.warm_structural_secret()

    after = sum(
        1 for thread in threading.enumerate() if thread.name == "strelton-redaction-warm"
    )
    assert after - before <= 1


def test_redaction_still_compiles_lazily_without_init():
    redaction._STRUCTURAL_SECRET = None
    assert redaction._structural_secret() is not None
    assert redaction._STRUCTURAL_SECRET is not None
