from __future__ import annotations

import functools
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Optional, cast

from strelton.integrations._handlers import HandlerRegistry
from strelton.observability.tracing import (
    capture_trace_context,
    continue_trace,
    start_transaction,
    tracing_enabled,
)


class CeleryError(ValueError):
    pass


_SIGNAL_CONNECTED = False
_OWNER: dict[str, CeleryInstrumentation] = {}
_OWNER_LOCK = threading.Lock()


@dataclass
class CeleryTaskState:
    task_id: str
    name: str
    started: float
    span: Any = None
    attempts: int = 0


@dataclass
class CeleryInstrumentation:
    handler: Optional[Callable[[dict[str, Any]], None]] = None
    tracing: Optional[bool] = None
    _active: dict[str, CeleryTaskState] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )
    _lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
    )

    def before(
        self,
        task: Any,
        task_id: str,
        *,
        attempts: int = 0,
    ) -> Optional[CeleryTaskState]:
        with _OWNER_LOCK:
            if task_id in _OWNER:
                return None
            _OWNER[task_id] = self
        name = str(getattr(task, "name", "") or "celery.task")
        headers = _headers(task)
        use_tracing = tracing_enabled() if self.tracing is None else self.tracing
        span = None
        if use_tracing:
            span = start_transaction(
                f"celery {name}",
                op="queue.process",
                attributes={
                    "messaging.system": "celery",
                    "messaging.destination.name": _queue(task),
                    "celery.task_id": task_id,
                    "celery.retries": int(attempts),
                },
                trace_context=continue_trace(headers),
            )
            span.__enter__()
        state = CeleryTaskState(task_id, name, time.perf_counter(), span, int(attempts))
        with self._lock:
            self._active[task_id] = state
        return state

    def after(
        self,
        task: Any,
        task_id: str,
        *,
        state_name: str = "ok",
        error: Optional[BaseException] = None,
    ) -> None:
        with self._lock:
            state = self._active.pop(task_id, None)
        with _OWNER_LOCK:
            if _OWNER.get(task_id) is self:
                del _OWNER[task_id]
        if state is None:
            return
        failed_state = state_name.upper() in {"FAILURE", "REVOKED"}
        failed = error is not None or failed_state
        status = "error" if failed else "ok"
        if state.span is not None:
            if failed:
                state.span.set_status(
                    "error",
                    type(error).__name__ if error is not None else "TaskFailure",
                )
            else:
                state.span.set_status("ok")
            state.span.finish()
        event: dict[str, Any] = {
            "type": "task",
            "framework": "celery",
            "task_id": task_id,
            "task_name": state.name,
            "queue": _queue(task),
            "status": status,
            "state": state_name,
            "retries": state.attempts,
            "duration_ms": round((time.perf_counter() - state.started) * 1000.0, 3),
        }
        if failed:
            event["error_type"] = (
                type(error).__name__ if error is not None else "TaskFailure"
            )
        if state.span is not None:
            event["trace_id"] = state.span.trace_id
            event["span_id"] = state.span.span_id
            event["parent_span_id"] = state.span.parent_span_id
        if self.handler is not None:
            try:
                self.handler(event)
            except Exception:
                return


def instrument_celery_task(
    task: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> Any:
    return _wrap_task(task, CeleryInstrumentation(handler=handler, tracing=tracing))


def _connect_task_failure() -> None:
    global _SIGNAL_CONNECTED
    if _SIGNAL_CONNECTED:
        return
    try:
        from celery.signals import task_failure
    except Exception:
        return

    def on_failure(
        sender: Any = None,
        task_id: Any = None,
        exception: Optional[BaseException] = None,
        **_kwargs: Any,
    ) -> None:
        if exception is None:
            return
        from .web import _is_captured, report_exception

        if _is_captured(exception):
            return
        report_exception(
            exception,
            framework="celery",
            mechanism="task",
            task_name=str(getattr(sender, "name", "") or ""),
            task_id=str(task_id or ""),
        )

    task_failure.connect(on_failure, weak=False, dispatch_uid="strelton.task_failure")
    _SIGNAL_CONNECTED = True


def _install_propagation() -> None:
    from celery.app.base import Celery
    from celery.app.task import Task

    if getattr(Task, "_strelton_propagation", False):
        return

    def with_trace(kwargs: dict[str, Any]) -> dict[str, Any]:
        context = capture_trace_context()
        if context is None:
            return kwargs
        headers = dict(kwargs.get("headers") or {})
        headers.update(context.to_headers())
        kwargs["headers"] = headers
        return kwargs

    original_apply_async = Task.apply_async

    @functools.wraps(original_apply_async)
    def apply_async(self: Any, *args: Any, **kwargs: Any) -> Any:
        return original_apply_async(self, *args, **with_trace(kwargs))

    original_send_task = Celery.send_task

    @functools.wraps(original_send_task)
    def send_task(self: Any, *args: Any, **kwargs: Any) -> Any:
        return original_send_task(self, *args, **with_trace(kwargs))

    Task.apply_async = apply_async
    Celery.send_task = send_task
    Task._strelton_propagation = True


_HANDLERS = HandlerRegistry()


def install_celery(
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> None:
    from celery.app.task import Task

    _connect_task_failure()
    _install_propagation()
    _HANDLERS.register("celery", handler)
    if getattr(Task, "_strelton_auto", False):
        return
    instrumentation = CeleryInstrumentation(
        handler=_HANDLERS.dispatcher("celery"), tracing=tracing
    )
    original = Task.__call__

    def call(self: Any, *args: Any, **kwargs: Any) -> Any:
        task_id = str(getattr(self.request, "id", "") or "local")
        state = instrumentation.before(
            self,
            task_id,
            attempts=int(getattr(self.request, "retries", 0) or 0),
        )
        try:
            result = original(self, *args, **kwargs)
        except BaseException as exc:
            if state is None:
                raise
            instrumentation.after(self, task_id, error=exc)
            from .web import report_exception

            report_exception(
                exc,
                framework="celery",
                mechanism="task",
                transaction=f"celery {state.name}",
                task_name=state.name,
                task_id=task_id,
            )
            raise
        if state is not None:
            instrumentation.after(self, task_id, state_name="success")
        return result

    Task.__call__ = call
    Task._strelton_auto = True
    from .registry import mark_integration

    mark_integration("celery", "INSTRUMENTED")


def _connect_app_signals(app: Any, instrumentation: CeleryInstrumentation) -> None:
    from celery.signals import task_postrun, task_prerun

    def _prerun(sender: Any = None, task_id: Any = None, **_kwargs: Any) -> None:
        if sender is None or getattr(sender, "app", None) is not app:
            return
        instrumentation.before(
            sender,
            str(task_id or "local"),
            attempts=int(getattr(sender.request, "retries", 0) or 0),
        )

    def _postrun(
        sender: Any = None,
        task_id: Any = None,
        state: Any = None,
        **_kwargs: Any,
    ) -> None:
        if sender is None or getattr(sender, "app", None) is not app:
            return
        instrumentation.after(
            sender,
            str(task_id or "local"),
            state_name=str(state or "SUCCESS"),
        )

    dispatch = f"strelton.instrument.{id(app)}"
    task_prerun.connect(_prerun, weak=False, dispatch_uid=f"{dispatch}.pre")
    task_postrun.connect(_postrun, weak=False, dispatch_uid=f"{dispatch}.post")


def instrument_celery(
    app: Any,
    *,
    handler: Optional[Callable[[dict[str, Any]], None]] = None,
    tracing: Optional[bool] = None,
) -> CeleryInstrumentation:
    existing = getattr(app, "_strelton_instrumentation", None)
    if existing is not None:
        return cast(CeleryInstrumentation, existing)
    _install_propagation()
    _connect_task_failure()
    instrumentation = CeleryInstrumentation(handler=handler, tracing=tracing)
    _connect_app_signals(app, instrumentation)
    app._strelton_instrumentation = instrumentation
    return instrumentation


def _wrap_task(task: Any, instrumentation: CeleryInstrumentation) -> Any:
    original = task.run

    def run(*args: Any, **kwargs: Any) -> Any:
        task_id = str(getattr(task.request, "id", "") or "local")
        state = instrumentation.before(
            task,
            task_id,
            attempts=int(getattr(task.request, "retries", 0) or 0),
        )
        try:
            result = original(*args, **kwargs)
        except BaseException as exc:
            if state is not None:
                instrumentation.after(task, task_id, error=exc)
            raise
        if state is not None:
            instrumentation.after(task, task_id, state_name="success")
        return result

    task.run = run
    task._strelton_instrumented = True
    return task


def _headers(task: Any) -> Mapping[str, Any]:
    request = getattr(task, "request", None)
    headers = getattr(request, "headers", None)
    return headers if isinstance(headers, Mapping) else {}


def _queue(task: Any) -> str:
    request = getattr(task, "request", None)
    delivery = getattr(request, "delivery_info", None)
    if isinstance(delivery, Mapping):
        return str(delivery.get("routing_key", ""))
    return ""


__all__ = [
    "CeleryError",
    "CeleryInstrumentation",
    "CeleryTaskState",
    "install_celery",
    "instrument_celery",
    "instrument_celery_task",
]
