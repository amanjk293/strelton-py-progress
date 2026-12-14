from __future__ import annotations

import sys
from collections.abc import Mapping
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.integrations.orchestration import instrument_orchestrator

_MARKER = "__strelton_orchestration__"

_SPECS = {
    "airflow.models.baseoperator": (("BaseOperator", ("execute",)),),
    "temporalio.client": (("Client", ("start_workflow", "execute_workflow")),),
    "prefect.tasks": (("Task", ("run",)),),
}

_KINDS = {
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
    if not callable(original) or getattr(original, _MARKER, False):
        return False
    wrapper = instrument_orchestrator(kind, method, handler=handler)(original)
    setattr(wrapper, _MARKER, True)
    try:
        setattr(cls, method, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _on_orchestration_import(name: str) -> None:
    if name.split(".", 1)[0] in {"airflow", "temporalio", "prefect"}:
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
    return patched


__all__ = ["install_orchestration_instrumentation"]
