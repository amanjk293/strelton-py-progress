from __future__ import annotations

import functools
import inspect
import sys
import time
from collections.abc import Mapping
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.observability.tracing import start_span

_MARKER = "__strelton_agent_framework__"

_ORIGINAL_ATTR = "__strelton_original__"
_HANDLER_ATTR = "__strelton_handler__"

_SPECS = {
    "crewai": (("Crew", ("kickoff", "kickoff_async", "kickoff_for_each")),),
    "pydantic_ai": (("Agent", ("run", "run_sync")),),
    "autogen": (("ConversableAgent", ("generate_reply", "initiate_chat")),),
    "autogen_agentchat.agents": (("AssistantAgent", ("run",)),),
    "semantic_kernel": (("Kernel", ("invoke", "invoke_prompt")),),
    "agno": (("Agent", ("run", "arun")),),
    "agno.agent": (("Agent", ("run", "arun")),),
    "agents": (("Runner", ("run", "run_sync")),),
}

_FRAMEWORK_NAMES = {
    "crewai": "crewai",
    "pydantic_ai": "pydantic_ai",
    "autogen": "autogen",
    "autogen_agentchat.agents": "autogen",
    "semantic_kernel": "semantic_kernel",
    "agno": "agno",
    "agno.agent": "agno",
    "agents": "openai_agents",
}

_ROOTS = {module_name.split(".", 1)[0] for module_name in _SPECS}


def _finish(
    span: Any,
    framework: str,
    kind: str,
    started: float,
    handler: Optional[Callable[[dict[str, Any]], Any]],
    *,
    error: Optional[BaseException] = None,
) -> None:
    duration_ms = (time.perf_counter() - started) * 1000.0
    span.set_attribute("ai.framework", framework)
    span.set_attribute("ai.kind", kind)
    span.set_attribute("ai.duration_ms", round(duration_ms, 3))
    if error is not None:
        span.set_status("error", type(error).__name__)
    else:
        span.set_status("ok")
    span.finish()
    if handler is None:
        return
    handler(
        {
            "type": "ai_framework",
            "framework": framework,
            "kind": kind,
            "name": kind,
            "status": "error" if error is not None else "ok",
            "duration_ms": round(duration_ms, 3),
            "error_type": type(error).__name__ if error is not None else None,
        }
    )


def _instrument_method(
    func: Callable[..., Any],
    framework: str,
    kind: str,
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> Callable[..., Any]:
    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            span = start_span(
                f"{framework} {kind}",
                op="ai.agent",
                attributes={"ai.framework": framework, "ai.kind": kind},
                bind=False,
            )
            try:
                result = await func(*args, **kwargs)
            except Exception as exc:
                _finish(span, framework, kind, started, handler, error=exc)
                raise
            _finish(span, framework, kind, started, handler)
            return result

        return async_wrapper

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        span = start_span(
            f"{framework} {kind}",
            op="ai.agent",
            attributes={"ai.framework": framework, "ai.kind": kind},
            bind=False,
        )
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            _finish(span, framework, kind, started, handler, error=exc)
            raise
        _finish(span, framework, kind, started, handler)
        return result

    return wrapper


def _install_method(
    cls: Any,
    method: str,
    framework: str,
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> bool:
    original = getattr(cls, method, None)
    if not callable(original):
        return False
    if getattr(original, _MARKER, False):
        existing_handler = getattr(original, "__strelton_handler__", None)
        if handler is None or existing_handler is handler or existing_handler == handler:
            return False
        original = getattr(original, "__strelton_original__", None)
        if not callable(original):
            return False
    wrapper = _instrument_method(original, framework, method, handler)
    setattr(wrapper, _MARKER, True)
    setattr(wrapper, _ORIGINAL_ATTR, original)
    setattr(wrapper, _HANDLER_ATTR, handler)
    descriptor = inspect.getattr_static(cls, method, None)
    try:
        if isinstance(descriptor, (classmethod, staticmethod)):
            setattr(cls, method, staticmethod(wrapper))
        else:
            setattr(cls, method, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _on_agent_framework_import(name: str) -> None:
    if name.split(".", 1)[0] in _ROOTS:
        instrument_agent_frameworks()


def instrument_agent_frameworks(
    modules: Optional[Mapping[str, Any]] = None,
    *,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> list[str]:
    register_import_callback(_on_agent_framework_import)
    patched: list[str] = []
    for module_name, classes in _SPECS.items():
        module = (
            modules.get(module_name)
            if modules is not None
            else sys.modules.get(module_name)
        )
        if module is None:
            continue
        framework = _FRAMEWORK_NAMES.get(module_name, module_name)
        for class_name, methods in classes:
            cls = getattr(module, class_name, None)
            if cls is None:
                continue
            for method in methods:
                if _install_method(cls, method, framework, handler):
                    patched.append(f"{module_name}.{class_name}.{method}")
    return patched


__all__ = ["instrument_agent_frameworks"]
