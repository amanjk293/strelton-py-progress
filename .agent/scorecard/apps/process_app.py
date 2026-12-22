from __future__ import annotations

import gc
import multiprocessing
import os

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def _child_crash_target():
    raise ValueError("pool worker died")


def raise_in_child_process():
    process = multiprocessing.Process(target=_child_crash_target)
    process.start()
    process.join()


class _Unraisable:
    def __del__(self):
        raise RuntimeError("unraisable del failure")


def raise_unraisable_del():
    doomed = _Unraisable()
    del doomed
    gc.collect()


def _flush_active_sdk():
    import sys

    if "sentry_sdk" in sys.modules:
        import sentry_sdk

        sentry_sdk.flush(2.0)
        return
    import strelton

    strelton.close(2.0)


def _fork_child_body():
    try:
        raise RuntimeError("failure after fork")
    except RuntimeError as exc:
        import sys

        if "sentry_sdk" in sys.modules:
            import sentry_sdk

            sentry_sdk.capture_exception(exc)
        else:
            import strelton

            strelton.capture_exception(exc)
    _flush_active_sdk()
    os._exit(0)


def raise_after_fork():
    pid = os.fork()
    if pid == 0:
        _fork_child_body()
    os.waitpid(pid, 0)


FAILURES = {
    "process_child_crash": {
        "call": raise_in_child_process,
        "cross_process": True,
        "expect_type": "ValueError",
        "expect_function": "_child_crash_target",
        "expect_mechanism": "multiprocessing",
    },
    "process_unraisable_del": {
        "call": raise_unraisable_del,
        "expect_type": "RuntimeError",
        "expect_function": "__del__",
        "expect_mechanism": "unraisable",
    },
    "process_after_fork": {
        "call": raise_after_fork,
        "cross_process": True,
        "expect_type": "RuntimeError",
        "expect_function": "_fork_child_body",
    },
}
