import uuid

import pytest

pytest.importorskip("langchain_core")

from langchain_core.callbacks.manager import CallbackManager
from langchain_core.outputs import Generation, LLMResult

from strelton.ai.langchain import StreltonLangChainHandler, instrument_langchain
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_langchain_callback_manager_attaches_and_emits():
    events = []
    spans = []
    handler = StreltonLangChainHandler(events.append)
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        assert "BaseCallbackManager" in instrument_langchain(handler)
        manager = CallbackManager(handlers=[])
        assert handler in manager.handlers
        run_id = uuid.uuid4()
        run = manager.on_llm_start({"name": "fake"}, ["hi"], run_id=run_id)[0]
        run.on_llm_end(
            LLMResult(
                generations=[[Generation(text="ok")]],
                llm_output={"token_usage": {"prompt_tokens": 2, "completion_tokens": 3}},
            )
        )
    finally:
        set_span_sink(None)
    assert events[-1]["framework"] == "langchain"
    assert events[-1]["kind"] == "llm"
    assert events[-1]["name"] == "fake"
    assert events[-1]["status"] == "ok"
    assert events[-1]["input_tokens"] == 2
    assert events[-1]["output_tokens"] == 3
    assert events[-1]["run_id"] == str(run_id)
    assert spans[-1]["op"] == "ai.llm"
