from __future__ import annotations

import importlib
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.observability.tracing import start_span

_LLAMA_ROOTS = frozenset({"llama_index"})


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


def _int(value: Any) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _tokens(event: Any) -> tuple[Optional[int], Optional[int]]:
    response = _value(event, "response")
    raw = _value(response, "raw")
    usage = _value(raw, "usage", "usage_metadata", "token_usage")
    input_tokens = _int(
        _value(usage, "prompt_tokens", "input_tokens", "input_token_count")
    )
    output_tokens = _int(
        _value(usage, "completion_tokens", "output_tokens", "output_token_count")
    )
    return input_tokens, output_tokens


class StreltonLlamaIndexHandler:
    def __init__(
        self,
        handler: Optional[Callable[[dict[str, Any]], Any]] = None,
        *,
        max_runs: int = 1024,
    ) -> None:
        self.handler = handler
        self.max_runs = max(1, int(max_runs))
        self._runs: dict[str, _Run] = {}

    def handle(self, event: Any) -> None:
        name = type(event).__name__
        span_id = str(
            _value(event, "span_id", "id_") or f"{name}-{time.perf_counter_ns()}"
        )
        if name.endswith("StartEvent"):
            self._start(name[: -len("StartEvent")], span_id, event)
        elif name.endswith("EndEvent"):
            self._end(name[: -len("EndEvent")], span_id, event)

    def _start(self, kind: str, span_id: str, event: Any) -> None:
        if span_id in self._runs:
            return
        if len(self._runs) >= self.max_runs:
            self._runs.pop(next(iter(self._runs)), None)
        span = start_span(
            f"llamaindex {kind}",
            op="ai.llamaindex",
            attributes={"ai.framework": "llamaindex", "ai.kind": kind},
            bind=False,
        )
        self._runs[span_id] = _Run(kind, kind, time.perf_counter(), span)

    def _end(self, kind: str, span_id: str, event: Any) -> None:
        run = self._runs.pop(span_id, None)
        if run is None:
            return
        error = _value(event, "exception", "error")
        input_tokens, output_tokens = _tokens(event)
        duration_ms = (time.perf_counter() - run.started) * 1000.0
        run.span.set_attribute("ai.kind", kind)
        run.span.set_attribute("ai.duration_ms", round(duration_ms, 3))
        if input_tokens is not None:
            run.span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
        if output_tokens is not None:
            run.span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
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
                "framework": "llamaindex",
                "kind": kind,
                "name": run.name,
                "status": "error" if error is not None else "ok",
                "duration_ms": round(duration_ms, 3),
                "error_type": type(error).__name__ if error is not None else None,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "span_id": span_id,
            }
        )


_DEFAULT_HANDLER: Optional[StreltonLlamaIndexHandler] = None


def _on_llamaindex_import(name: str) -> None:
    if name.split(".", 1)[0] in _LLAMA_ROOTS:
        instrument_llamaindex()


def instrument_llamaindex(
    handler: Optional[StreltonLlamaIndexHandler] = None,
    *,
    dispatcher: Optional[Any] = None,
) -> list[str]:
    register_import_callback(_on_llamaindex_import)
    if dispatcher is None:
        try:
            module = importlib.import_module("llama_index.core.instrumentation")
        except ImportError:
            return []
        get_dispatcher = getattr(module, "get_dispatcher", None)
        if not callable(get_dispatcher):
            return []
        dispatcher = get_dispatcher()
    add_event_handler = getattr(dispatcher, "add_event_handler", None)
    if not callable(add_event_handler):
        return []
    global _DEFAULT_HANDLER
    if handler is None:
        if _DEFAULT_HANDLER is None:
            _DEFAULT_HANDLER = StreltonLlamaIndexHandler()
        handler = _DEFAULT_HANDLER
    attached = getattr(dispatcher, "__strelton_llamaindex_handlers__", None)
    if attached is None:
        attached = []
        dispatcher.__strelton_llamaindex_handlers__ = attached
    if any(existing is handler for existing in attached):
        return []
    add_event_handler(handler)
    attached.append(handler)
    dispatcher.__strelton_llamaindex__ = True
    return [type(dispatcher).__name__]


__all__ = ["StreltonLlamaIndexHandler", "instrument_llamaindex"]
