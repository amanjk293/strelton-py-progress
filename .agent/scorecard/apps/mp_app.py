from __future__ import annotations

import json
import multiprocessing
import os
import tempfile

STRELTON_DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"
SENTRY_DSN = "https://public@" + "example.invalid" + "/1"

EVENTS: list = []


def _sink(path: str):
    def handle(event) -> None:
        with open(path, "a", encoding="utf-8") as handle_file:
            handle_file.write(json.dumps(event, default=str) + "\n")

    return handle


def _child_init(path: str) -> None:
    sdk = os.environ.get("SCORECARD_SDK", "strelton")
    sink = _sink(path)
    if sdk == "strelton":
        import strelton

        strelton.init(
            dsn=STRELTON_DSN,
            dry_run=True,
            handler=sink,
            environment="scorecard",
            release="1.0.0",
            tracing=False,
        )
    else:
        import sentry_sdk

        def before_send(event, hint):
            sink(event)
            return None

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            before_send=before_send,
            environment="scorecard",
            release="1.0.0",
            traces_sample_rate=0.0,
        )


def _child_close() -> None:
    sdk = os.environ.get("SCORECARD_SDK", "strelton")
    if sdk == "strelton":
        import strelton

        strelton.close(5.0)
    else:
        import sentry_sdk

        sentry_sdk.flush(5.0)


def _collect(path: str) -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle_file:
        for line in handle_file:
            line = line.strip()
            if line:
                EVENTS.append(json.loads(line))


def _events_path() -> str:
    handle, path = tempfile.mkstemp(prefix="strelton-mp-", suffix=".jsonl")
    os.close(handle)
    os.unlink(path)
    return path


def _pool_worker(path: str) -> None:
    _child_init(path)
    raise RuntimeError("pool worker failure")


def run_pool_worker(name: str) -> None:
    path = _events_path()
    ctx = multiprocessing.get_context("fork")
    pool = ctx.Pool(1)
    pool.apply_async(_pool_worker, (path,))
    pool.close()
    pool.join()
    _collect(path)


class _Boom:
    def __del__(self) -> None:
        raise RuntimeError("unraisable destructor failure")


def run_unraisable(name: str) -> None:
    import gc

    _Boom()
    gc.collect()


def _forked_child(path: str) -> None:
    _child_init(path)
    try:
        raise RuntimeError("after fork failure")
    except RuntimeError:
        import sys

        sys.excepthook(*sys.exc_info())
    _child_close()


def run_after_fork(name: str) -> None:
    path = _events_path()
    pid = os.fork()
    if pid == 0:
        try:
            _forked_child(path)
        finally:
            os._exit(0)
    os.waitpid(pid, 0)
    _collect(path)


FAILURES = {
    "mp_pool_worker": {
        "run": run_pool_worker,
        "expect_type": "RuntimeError",
        "expect_function": "_pool_worker",
        "expect_in_frames": "pool worker failure",
    },
    "mp_unraisable": {
        "run": run_unraisable,
        "expect_type": "RuntimeError",
        "expect_function": "__del__",
        "expect_in_frames": "unraisable destructor failure",
    },
    "mp_after_fork": {
        "run": run_after_fork,
        "expect_type": "RuntimeError",
        "expect_function": "_forked_child",
        "expect_in_frames": "after fork failure",
    },
}
