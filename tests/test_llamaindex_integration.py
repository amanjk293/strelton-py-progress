import pytest

pytest.importorskip("llama_index.core")

from llama_index.core.base.llms.types import CompletionResponse
from llama_index.core.instrumentation import get_dispatcher
from llama_index.core.instrumentation.dispatcher import Dispatcher
from llama_index.core.instrumentation.events.llm import (
    LLMCompletionEndEvent,
    LLMCompletionStartEvent,
)

from strelton.ai.llamaindex import (
    StreltonLlamaIndexHandler,
    instrument_llamaindex,
)
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_llamaindex_dispatcher_attaches_and_emits():
    events = []
    spans = []
    handler = StreltonLlamaIndexHandler(events.append)
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        instrument_llamaindex(handler)
        assert getattr(Dispatcher, "__strelton_llamaindex__", False) or getattr(
            get_dispatcher(), "__strelton_llamaindex__", False
        )
        dispatcher = get_dispatcher()
        assert handler in dispatcher.event_handlers
        dispatcher.event(
            LLMCompletionStartEvent(
                prompt="hi",
                additional_kwargs={},
                model_dict={"model": "fake"},
                span_id="span-1",
            )
        )
        dispatcher.event(
            LLMCompletionEndEvent(
                prompt="hi",
                response=CompletionResponse(
                    text="ok",
                    raw={"usage": {"prompt_tokens": 2, "completion_tokens": 3}},
                ),
                span_id="span-1",
            )
        )
    finally:
        set_span_sink(None)
    assert events[-1]["framework"] == "llamaindex"
    assert events[-1]["kind"] == "LLMCompletion"
    assert events[-1]["status"] == "ok"
    assert events[-1]["input_tokens"] == 2
    assert events[-1]["output_tokens"] == 3
    assert events[-1]["span_id"] == "span-1"
    assert spans[-1]["op"] == "ai.llamaindex"
