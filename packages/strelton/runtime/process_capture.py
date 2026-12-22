from __future__ import annotations

import contextlib
import multiprocessing.process as _mp_process
from collections.abc import Callable
from typing import Any, Optional

from strelton.core.stack import capture_exception

_Handler = Callable[[dict[str, Any]], None]

_INSTALLED = False
_ORIGINAL_RUN: Optional[Any] = None
_HANDLER: Optional[_Handler] = None
_FLUSH: Optional[Callable[[], Any]] = None
_FLUSH_TIMEOUT = 2.0


def install_process_capture(
    handler: _Handler,
    flush: Optional[Callable[[], Any]] = None,
    flush_timeout: float = 2.0,
) -> bool:
    global _INSTALLED, _ORIGINAL_RUN, _HANDLER, _FLUSH, _FLUSH_TIMEOUT
    _HANDLER = handler
    _FLUSH = flush
    _FLUSH_TIMEOUT = max(0.0, float(flush_timeout))
    if _INSTALLED:
        return False
    base = getattr(_mp_process, "BaseProcess", None)
    original = getattr(base, "run", None)
    if base is None or original is None:
        return False
    _ORIGINAL_RUN = original

    def run(self: Any) -> Any:
        try:
            return original(self)
        except BaseException as exc:
            _capture_child_failure(exc, self)
            raise

    hooked: Any = run
    hooked._strelton_process_capture = True
    run.__name__ = getattr(original, "__name__", "run")
    run.__qualname__ = getattr(original, "__qualname__", "BaseProcess.run")
    patched: Any = base
    patched.run = run
    _INSTALLED = True
    return True


def uninstall_process_capture() -> bool:
    global _INSTALLED, _ORIGINAL_RUN
    if not _INSTALLED or _ORIGINAL_RUN is None:
        return False
    base = getattr(_mp_process, "BaseProcess", None)
    if base is not None:
        patched: Any = base
        patched.run = _ORIGINAL_RUN
    _INSTALLED = False
    _ORIGINAL_RUN = None
    return True


def process_capture_installed() -> bool:
    return _INSTALLED


def _capture_child_failure(exc: BaseException, process: Any) -> None:
    handler = _HANDLER
    if handler is None:
        return
    if getattr(exc, "__strelton_captured__", False):
        return
    try:
        snapshot = capture_exception(exc)
        snapshot["mechanism"] = {"type": "multiprocessing", "handled": False}
        snapshot["child_process"] = _process_details(process)
        handler(snapshot)
        with contextlib.suppress(Exception):
            exc.__dict__["__strelton_captured__"] = True
    except Exception:
        return
    _flush_child()


def _flush_child() -> None:
    flush = _FLUSH
    if flush is None:
        return
    try:
        flush()
    except Exception:
        return


def _process_details(process: Any) -> dict[str, Any]:
    details: dict[str, Any] = {}
    try:
        name = process.name
    except Exception:
        name = ""
    if isinstance(name, str) and name:
        details["name"] = name[:256]
    with contextlib.suppress(Exception):
        details["pid"] = int(process.pid)
    try:
        target = process._target
    except Exception:
        target = None
    label = getattr(target, "__qualname__", None) or getattr(target, "__name__", None)
    if isinstance(label, str) and label:
        details["target"] = label[:256]
    return details


__all__ = [
    "install_process_capture",
    "process_capture_installed",
    "uninstall_process_capture",
]
