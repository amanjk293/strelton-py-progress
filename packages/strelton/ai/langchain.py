from __future__ import annotations

import importlib
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.observability.tracing import start_span

_LANGCHAIN_ROOTS = frozenset({"langchain", "langchain_core", "langgraph"})


@dataclass
class _Run:
    kind: str
    name: str
    started: float
    span: Any
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None


def _value(source: Any, *keys: str) -> Any:
    for key in keys:
        if isinstance(source, dict) and key in source:
            return source[key]
        result = getattr(source, key, None)
        if result is not None:
            return result
    return None


def _name(serialized: Any, fallback: str) -> str:
    value = _value(serialized, "name", "id")
    if value:
        return str(value).rsplit(".", 1)[-1][:128]
    kwargs = _value(serialized, "kwargs")
    model = _value(kwargs, "model", "model_name")
    return str(model or fallback)[:128]


def _int(value: Any) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _tokens(response: Any) -> tuple[Optional[int], Optional[int]]:
    output = _value(response, "llm_output")
    usage = _value(output, "token_usage", "usage")
    input_tokens = _int(
        _value(usage, "prompt_tokens", "input_tokens", "input_token_count")
    )
    output_tokens = _int(
        _value(usage, "completion_tokens", "output_tokens", "output_token_count")
    )
    generations = _value(response, "generations")
    if isinstance(generations, (list, tuple)) and generations:
        first = generations[0]
        if isinstance(first, (list, tuple)) and first:
            message = _value(first[0], "message")
            metadata = _value(message, "usage_metadata", "response_metadata")
            input_tokens = input_tokens or _int(
                _value(metadata, "input_tokens", "prompt_tokens")
            )
            output_tokens = output_tokens or _int(
                _value(metadata, "output_tokens", "completion_tokens")
            )
    return input_tokens, output_tokens


class StreltonLangChainHandler:
    ignore_llm = False
    ignore_chat_model = False
    ignore_chain = False
    ignore_agent = False
    ignore_retriever = False
    raise_error = False
    run_inline = False

    def __init__(
        self,
        handler: Optional[Callable[[dict[str, Any]], Any]] = None,
        *,
        max_runs: int = 1024,
    ) -> None:
        self.handler = handler
        self.max_runs = max(1, int(max_runs))
        self._runs: dict[str, _Run] = {}

    def on_llm_start(self, serialized: Any, prompts: Any, **kwargs: Any) -> None:
        self._start("llm", serialized, kwargs)

    def on_chat_model_start(
        self, serialized: Any, messages: Any, **kwargs: Any
    ) -> None:
        self._start("llm", serialized, kwargs)

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        input_tokens, output_tokens = _tokens(response)
        self._end(kwargs, input_tokens=input_tokens, output_tokens=output_tokens)

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        self._error(error, kwargs)

    def on_chain_start(
        self, serialized: Any, inputs: Any, **kwargs: Any
    ) -> None:
        self._start("chain", serialized, kwargs)

    def on_chain_end(self, outputs: Any, **kwargs: Any) -> None:
        self._end(kwargs)

    def on_chain_error(self, error: BaseException, **kwargs: Any) -> None:
        self._error(error, kwargs)

    def on_tool_start(self, serialized: Any, input_str: Any, **kwargs: Any) -> None:
        self._start("tool", serialized, kwargs)

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        self._end(kwargs)

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        self._error(error, kwargs)

    def on_retriever_start(
        self, serialized: Any, query: Any, **kwargs: Any
    ) -> None:
        self._start("retriever", serialized, kwargs)

    def on_retriever_end(self, documents: Any, **kwargs: Any) -> None:
        run = self._pop(kwargs)
        if run is not None:
            count = len(documents) if isinstance(documents, (list, tuple)) else 0
            run.span.set_attribute("retriever.result_count", count)
        self._finish(run, kwargs)

    def on_retriever_error(self, error: BaseException, **kwargs: Any) -> None:
        self._error(error, kwargs)

    def on_agent_action(self, action: Any, **kwargs: Any) -> None:
        self._start("agent", {"name": _value(action, "tool") or "agent"}, kwargs)

    def on_agent_finish(self, finish: Any, **kwargs: Any) -> None:
        self._end(kwargs)

    def _start(self, kind: str, serialized: Any, kwargs: dict[str, Any]) -> None:
        run_id = str(kwargs.get("run_id") or f"{kind}-{time.perf_counter_ns()}")
        if run_id in self._runs:
            return
        if len(self._runs) >= self.max_runs:
            oldest = next(iter(self._runs))
            self._runs.pop(oldest, None)
        name = _name(serialized, kind)
        span = start_span(
            f"langchain {kind} {name}",
            op=f"ai.{kind}",
            attributes={"ai.framework": "langchain", "ai.kind": kind},
            bind=False,
        )
        self._runs[run_id] = _Run(kind, name, time.perf_counter(), span)

    def _end(
        self,
        kwargs: dict[str, Any],
        *,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
    ) -> None:
        run = self._pop(kwargs)
        if run is None:
            return
        run.input_tokens = input_tokens
        run.output_tokens = output_tokens
        self._finish(run, kwargs)

    def _error(self, error: BaseException, kwargs: dict[str, Any]) -> None:
        run = self._pop(kwargs)
        if run is None:
            return
        self._finish(run, kwargs, error=error)

    def _pop(self, kwargs: dict[str, Any]) -> Optional[_Run]:
        run_id = kwargs.get("run_id")
        if run_id is None:
            return None
        return self._runs.pop(str(run_id), None)

    def _finish(
        self,
        run: Optional[_Run],
        kwargs: dict[str, Any],
        *,
        error: Optional[BaseException] = None,
    ) -> None:
        if run is None:
            return
        duration_ms = (time.perf_counter() - run.started) * 1000.0
        run.span.set_attribute("ai.name", run.name)
        run.span.set_attribute("ai.duration_ms", round(duration_ms, 3))
        if run.input_tokens is not None:
            run.span.set_attribute("gen_ai.usage.input_tokens", run.input_tokens)
        if run.output_tokens is not None:
            run.span.set_attribute("gen_ai.usage.output_tokens", run.output_tokens)
        if error is not None:
            run.span.set_status("error", type(error).__name__)
        else:
            run.span.set_status("ok")
        run.span.finish()
        if self.handler is None:
            return
        self.handler(
            {
                "type": "ai_framework",
                "framework": "langchain",
                "kind": run.kind,
                "name": run.name,
                "status": "error" if error is not None else "ok",
                "duration_ms": round(duration_ms, 3),
                "error_type": type(error).__name__ if error is not None else None,
                "input_tokens": run.input_tokens,
                "output_tokens": run.output_tokens,
                "run_id": str(kwargs.get("run_id") or ""),
            }
        )


_HANDLERS: list[StreltonLangChainHandler] = []
_DEFAULT_HANDLER: Optional[StreltonLangChainHandler] = None


def _register_handler(handler: StreltonLangChainHandler) -> None:
    if not any(existing is handler for existing in _HANDLERS):
        _HANDLERS.append(handler)


def _patch_manager(cls: Any) -> bool:
    if getattr(cls, "__strelton_langchain__", False):
        return False
    original = cls.__init__

    def patched_init(self: Any, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        handlers = getattr(self, "handlers", None)
        inheritable = getattr(self, "inheritable_handlers", None)
        for active in _HANDLERS:
            if isinstance(handlers, list) and active not in handlers:
                handlers.append(active)
            if isinstance(inheritable, list) and active not in inheritable:
                inheritable.append(active)

    cls.__init__ = patched_init
    cls.__strelton_langchain__ = True
    return True


def _on_langchain_import(name: str) -> None:
    if name.split(".", 1)[0] in _LANGCHAIN_ROOTS:
        instrument_langchain()


def instrument_langchain(
    handler: Optional[StreltonLangChainHandler] = None,
    *,
    manager: Optional[Any] = None,
) -> list[str]:
    register_import_callback(_on_langchain_import)
    if manager is None:
        try:
            manager = importlib.import_module("langchain_core.callbacks.manager")
        except ImportError:
            return []
    global _DEFAULT_HANDLER
    if handler is None:
        if _DEFAULT_HANDLER is None:
            _DEFAULT_HANDLER = StreltonLangChainHandler()
        handler = _DEFAULT_HANDLER
    _register_handler(handler)
    patched: list[str] = []
    for name in ("BaseCallbackManager", "CallbackManager", "AsyncCallbackManager"):
        cls = getattr(manager, name, None)
        if cls is not None and _patch_manager(cls):
            patched.append(name)
    return patched


__all__ = ["StreltonLangChainHandler", "instrument_langchain"]
