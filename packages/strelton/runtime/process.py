import contextlib
import os
import sys
import threading
import uuid
from dataclasses import dataclass
from typing import Any, Callable

_LOCK = threading.Lock()
_SEQUENCE = 0
_CALLBACKS: list[Callable[["ProcessIdentity"], None]] = []
_REGISTERED = False
_BOOT_ID = uuid.uuid4().hex


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    ppid: int
    process_id: str
    boot_id: str
    model: str


def detect_process_model() -> str:
    env = os.environ
    if (
        env.get("AWS_LAMBDA_FUNCTION_NAME")
        or env.get("FUNCTIONS_WORKER_RUNTIME")
        or env.get("K_SERVICE")
        or env.get("VERCEL")
    ):
        return "serverless"
    if (
        env.get("GUNICORN_CMD_ARGS")
        or env.get("UWSGI_ORIGINAL_PROC_NAME")
        or "uwsgi" in sys.modules
    ):
        return "prefork"
    if env.get("KUBERNETES_SERVICE_HOST") or env.get("DYNO"):
        return "container"
    return "single"


def _new_identity() -> ProcessIdentity:
    return ProcessIdentity(
        pid=os.getpid(),
        ppid=os.getppid(),
        process_id=uuid.uuid4().hex,
        boot_id=_BOOT_ID,
        model=detect_process_model(),
    )


_IDENTITY = _new_identity()


def process_identity() -> ProcessIdentity:
    global _IDENTITY
    identity = _IDENTITY
    if identity.pid == os.getpid():
        return identity
    with _LOCK:
        if _IDENTITY.pid != os.getpid():
            _IDENTITY = _new_identity()
        return _IDENTITY


def refresh_identity() -> ProcessIdentity:
    global _IDENTITY
    with _LOCK:
        _IDENTITY = _new_identity()
        return _IDENTITY


def next_sequence() -> int:
    global _SEQUENCE
    with _LOCK:
        _SEQUENCE += 1
        return _SEQUENCE


def install_fork_handler(callback: Callable[[ProcessIdentity], None]) -> None:
    global _REGISTERED
    with _LOCK:
        _CALLBACKS.append(callback)
        if _REGISTERED:
            return
        if hasattr(os, "register_at_fork"):
            os.register_at_fork(after_in_child=_after_fork)
        _REGISTERED = True


def _after_fork() -> None:
    global _LOCK, _IDENTITY, _SEQUENCE
    _LOCK = threading.Lock()
    _IDENTITY = _new_identity()
    _SEQUENCE = 0
    for callback in list(_CALLBACKS):
        with contextlib.suppress(Exception):
            callback(_IDENTITY)


_POOL_CAPTURE: list[Callable[[BaseException], object]] = []
_POOL_FLUSH: list[Callable[[], object]] = []
_POOL_INSTALLED = False


class _CapturedTask:
    __slots__ = ("func",)

    def __init__(self, func: Callable[..., object]) -> None:
        self.func = func

    def __call__(self, *args: object, **kwargs: object) -> object:
        try:
            return self.func(*args, **kwargs)
        except BaseException as exc:
            for capture in tuple(_POOL_CAPTURE):
                with contextlib.suppress(Exception):
                    capture(exc)
            for flusher in tuple(_POOL_FLUSH):
                with contextlib.suppress(Exception):
                    flusher()
            raise

    def __reduce__(self) -> tuple[object, ...]:
        return (_CapturedTask, (self.func,))


class _TaskQueueProxy:
    __slots__ = ("_inner",)

    def __init__(self, inner: object) -> None:
        object.__setattr__(self, "_inner", inner)

    def put(self, item: object) -> object:
        inner = object.__getattribute__(self, "_inner")
        return inner.put(_wrap_task(item))

    def __getattr__(self, name: str) -> object:
        return getattr(object.__getattribute__(self, "_inner"), name)


def _wrap_task(item: object) -> object:
    if isinstance(item, tuple) and len(item) == 2 and hasattr(item[0], "__iter__"):
        taskseq, marker = item
        if isinstance(taskseq, list):
            return ([_wrap_single(task) for task in taskseq], marker)
        return ((_wrap_single(task) for task in taskseq), marker)
    return _wrap_single(item)


def _wrap_single(item: object) -> object:
    if isinstance(item, tuple) and len(item) == 5:
        job, index, func, args, kwds = item
        if (
            callable(func)
            and not isinstance(func, _CapturedTask)
            and getattr(func, "__name__", "") != "_helper_reraises_exception"
        ):
            return (job, index, _CapturedTask(func), args, kwds)
    return item


def _patch_pool() -> None:
    global _POOL_INSTALLED
    module = sys.modules.get("multiprocessing.pool")
    if module is None:
        return
    with _LOCK:
        if _POOL_INSTALLED:
            return
        pool_cls = getattr(module, "Pool", None)
        if pool_cls is None:
            return
        original_init = pool_cls.__init__

        def patched_init(self: Any, *args: object, **kwargs: object) -> None:
            original_init(self, *args, **kwargs)
            queue = getattr(self, "_taskqueue", None)
            if queue is not None and not isinstance(queue, _TaskQueueProxy):
                self._taskqueue = _TaskQueueProxy(queue)

        pool_cls.__init__ = patched_init
        _POOL_INSTALLED = True


def _pool_import_callback(name: str) -> None:
    if name == "multiprocessing.pool":
        _patch_pool()


def install_pool_capture(
    capture: Callable[[BaseException], object],
    flush: Callable[[], object] | None = None,
) -> bool:
    _POOL_CAPTURE[:] = [capture]
    _POOL_FLUSH[:] = [flush] if flush is not None else []
    if "multiprocessing.pool" in sys.modules:
        _patch_pool()
        return _POOL_INSTALLED
    from strelton.core.import_hook import register_import_callback

    register_import_callback(_pool_import_callback)
    return True


__all__ = [
    "ProcessIdentity",
    "detect_process_model",
    "install_fork_handler",
    "install_pool_capture",
    "next_sequence",
    "process_identity",
    "refresh_identity",
]
