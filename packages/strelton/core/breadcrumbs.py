from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Optional, Protocol

from .safe_value import sanitize


class _Redacts(Protocol):
    def redact(self, value: Any) -> Any: ...

_DEFAULT_MAX = 100
_LOCK = threading.RLock()
_BUFFER: deque[dict[str, Any]] = deque(maxlen=_DEFAULT_MAX)
_REDACTOR: Optional[_Redacts] = None
_LOGGING_ENABLED = True
_HTTP_ENABLED = True
_DB_ENABLED = True
_BEFORE_HOOK: Optional[Callable[..., Any]] = None
_BEFORE_TIMEOUT = 0.0


def _redactor_instance() -> _Redacts:
    global _REDACTOR
    redactor = _REDACTOR
    if redactor is None:
        from .redaction import Redactor

        with _LOCK:
            if _REDACTOR is None:
                _REDACTOR = Redactor()
            redactor = _REDACTOR
    return redactor


def configure_breadcrumbs(
    *,
    max_items: int = _DEFAULT_MAX,
    redactor: Optional[_Redacts] = None,
    logging: bool = True,
    http: bool = True,
    db: bool = True,
) -> None:
    global _BUFFER, _REDACTOR, _LOGGING_ENABLED, _HTTP_ENABLED, _DB_ENABLED
    limit = max(0, int(max_items))
    with _LOCK:
        kept = list(_BUFFER)[-limit:] if limit else []
        _BUFFER = deque(kept, maxlen=limit)
        _REDACTOR = redactor
        _LOGGING_ENABLED = bool(logging)
        _HTTP_ENABLED = bool(http)
        _DB_ENABLED = bool(db)


def set_before_breadcrumb(
    hook: Optional[Callable[..., Any]],
    *,
    timeout: float = 0.0,
) -> None:
    global _BEFORE_HOOK, _BEFORE_TIMEOUT
    _BEFORE_HOOK = hook
    _BEFORE_TIMEOUT = max(0.0, float(timeout))


def add_breadcrumb(
    category: str,
    message: Any,
    *,
    level: str = "info",
    data: Optional[dict[str, Any]] = None,
    timestamp: Optional[float] = None,
    crumb_type: str = "default",
    hint: Optional[dict[str, Any]] = None,
) -> bool:
    try:
        record: dict[str, Any] = {
            "timestamp": time.time() if timestamp is None else float(timestamp),
            "category": str(category)[:64],
            "message": _message(message),
            "level": str(level)[:16],
            "type": str(crumb_type)[:32],
        }
        if data is not None:
            record["data"] = sanitize(data)
        redacted = _redactor_instance().redact(record)
        if isinstance(redacted, dict):
            record = redacted
        hook = _BEFORE_HOOK
        if hook is not None:
            try:
                result = _run_before_hook(hook, dict(record), hint or {})
            except Exception:
                result = record
            if result is None:
                return False
            if isinstance(result, dict):
                record = result
        with _LOCK:
            _BUFFER.append(record)
        return True
    except Exception:
        return False


def _run_before_hook(
    hook: Callable[..., Any],
    record: dict[str, Any],
    hint: dict[str, Any],
) -> Any:
    if _BEFORE_TIMEOUT <= 0:
        return hook(record, hint)
    outcome: dict[str, Any] = {}

    def run() -> None:
        try:
            outcome["value"] = hook(record, hint)
        except Exception as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(_BEFORE_TIMEOUT)
    if thread.is_alive():
        return record
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")


def get_breadcrumbs() -> tuple[dict[str, Any], ...]:
    if not _BUFFER:
        return ()
    with _LOCK:
        return tuple(dict(item) for item in _BUFFER)


def clear_breadcrumbs() -> None:
    with _LOCK:
        _BUFFER.clear()


def record_http(method: str, url: str, status: int) -> None:
    if not _HTTP_ENABLED:
        return
    add_breadcrumb(
        "http",
        f"{method.upper()} {url}",
        data={"method": method.upper(), "url": url, "status": status},
    )


def record_db(operation: str, target: str, duration_ms: float) -> None:
    if not _DB_ENABLED:
        return
    add_breadcrumb(
        "db",
        f"{operation.upper()} {target}",
        data={
            "operation": operation.upper(),
            "target": target,
            "duration_ms": duration_ms,
        },
    )


def record_console(stream: str, text: str) -> None:
    add_breadcrumb(
        "console",
        str(text)[:2048],
        level="debug",
        data={"stream": str(stream)[:16]},
    )


def record_queue(operation: str, destination: str, *, system: str = "") -> None:
    add_breadcrumb(
        "queue",
        f"{operation.upper()} {destination}"[:2048],
        data={
            "operation": operation.upper(),
            "destination": destination,
            "system": system,
        },
    )


def logging_enabled() -> bool:
    return _LOGGING_ENABLED


def _message(value: Any) -> str:
    safe = sanitize(value)
    if isinstance(safe, str):
        return safe[:2048]
    return str(safe)[:2048]


__all__ = [
    "add_breadcrumb",
    "clear_breadcrumbs",
    "configure_breadcrumbs",
    "get_breadcrumbs",
    "logging_enabled",
    "record_console",
    "record_db",
    "record_http",
    "record_queue",
    "set_before_breadcrumb",
]
