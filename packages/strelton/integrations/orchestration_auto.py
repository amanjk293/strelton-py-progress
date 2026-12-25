from __future__ import annotations

import functools
import sys
import time
from collections.abc import Mapping
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.integrations._handlers import HandlerRegistry
from strelton.integrations.orchestration import instrument_orchestrator
from strelton.observability.tracing import start_span

_MARKER = "__strelton_orchestration__"

_ORIGINAL_ATTR = "__strelton_original__"
_HANDLERS = HandlerRegistry()

_SPECS = {
    "airflow.sdk.bases.operator": (("BaseOperator", ("execute",)),),
    "airflow.models.baseoperator": (("BaseOperator", ("execute",)),),
    "temporalio.client": (("Client", ("start_workflow", "execute_workflow")),),
    "prefect.tasks": (("Task", ("run", "__call__")),),
}

_FUNCTIONS = {
    "dagster._core.execution.plan.compute": ("execute_core_compute",),
    "dagster._core.execution.plan.execute_step": ("execute_core_compute",),
}

_KINDS = {
    "airflow.sdk.bases.operator": "airflow",
    "airflow.models.baseoperator": "airflow",
    "temporalio.client": "temporal",
    "prefect.tasks": "prefect",
}


def _patch(
    cls: Any,
    method: str,
    kind: str,
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> bool:
    original = getattr(cls, method, None)
    if not callable(original):
        return False
    _HANDLERS.register(kind, handler)
    if getattr(original, _MARKER, False):
        return False
    wrapper = instrument_orchestrator(kind, method, handler=_HANDLERS.dispatcher(kind))(
        original
    )
    setattr(wrapper, _MARKER, True)
    setattr(wrapper, _ORIGINAL_ATTR, original)
    try:
        setattr(cls, method, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _root_error(error: BaseException) -> BaseException:
    current = error
    seen: set[int] = set()
    while True:
        cause = current.__cause__
        if cause is None or id(current) in seen:
            break
        seen.add(id(current))
        current = cause
    return current


def _dagster_name(step_context: Any, compute_fn: Any) -> str:
    op_def = getattr(step_context, "op_def", None)
    name = getattr(op_def, "name", None)
    if name:
        return str(name)
    step = getattr(step_context, "step", None)
    node_handle = getattr(step, "node_handle", None)
    name = getattr(node_handle, "name", None)
    if name:
        return str(name)
    return str(getattr(compute_fn, "__name__", "op"))


def _dagster_compute(
    original: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> Callable[..., Any]:
    @functools.wraps(original)
    def wrapper(
        step_context: Any,
        inputs: Any,
        compute_fn: Any,
        compute_context: Any,
    ) -> Any:
        name = _dagster_name(step_context, compute_fn)
        started = time.perf_counter()
        span = start_span(
            f"dagster {name}",
            op="orchestration",
            attributes={"orchestration.kind": "dagster"},
            bind=False,
        )
        state = "success"
        try:
            yield from original(step_context, inputs, compute_fn, compute_context)
        except GeneratorExit:
            raise
        except Exception as exc:
            state = "failed"
            root = _root_error(exc)
            span.set_status("error", type(root).__name__)
            _emit(handler, "dagster", name, started, state, root)
            raise
        else:
            _emit(handler, "dagster", name, started, state)
        finally:
            if state == "success":
                span.set_status("ok")
            span.finish()

    return wrapper


def _emit(
    handler: Optional[Callable[[dict[str, Any]], Any]],
    kind: str,
    name: str,
    started: float,
    state: str,
    error: Optional[BaseException] = None,
) -> None:
    if handler is None:
        return
    root = _root_error(error) if error is not None else None
    handler(
        {
            "type": "orchestration",
            "kind": kind,
            "task": name,
            "state": state,
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "error_type": type(root).__name__ if root is not None else None,
        }
    )


def _patch_function(
    module: Any,
    name: str,
    kind: str,
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> bool:
    original = getattr(module, name, None)
    if not callable(original):
        return False
    _HANDLERS.register("dagster", handler)
    if getattr(original, _MARKER, False):
        return False
    wrapper = _dagster_compute(original, _HANDLERS.dispatcher("dagster"))
    setattr(wrapper, _MARKER, True)
    setattr(wrapper, _ORIGINAL_ATTR, original)
    try:
        setattr(module, name, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _on_orchestration_import(name: str) -> None:
    if name.split(".", 1)[0] in {"airflow", "temporalio", "prefect", "dagster"}:
        install_orchestration_instrumentation()


def install_orchestration_instrumentation(
    modules: Optional[Mapping[str, Any]] = None,
    *,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> list[str]:
    register_import_callback(_on_orchestration_import)
    patched: list[str] = []
    for module_name, classes in _SPECS.items():
        module = (
            modules.get(module_name)
            if modules is not None
            else sys.modules.get(module_name)
        )
        if module is None:
            continue
        kind = _KINDS[module_name]
        for class_name, methods in classes:
            cls = getattr(module, class_name, None)
            if cls is None:
                continue
            for method in methods:
                if _patch(cls, method, kind, handler):
                    patched.append(f"{module_name}.{class_name}.{method}")
    for module_name, functions in _FUNCTIONS.items():
        module = (
            modules.get(module_name)
            if modules is not None
            else sys.modules.get(module_name)
        )
        if module is None:
            continue
        for function in functions:
            if _patch_function(module, function, "dagster", handler):
                patched.append(f"{module_name}.{function}")
    return patched


__all__ = ["install_orchestration_instrumentation"]
