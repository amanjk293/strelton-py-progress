import asyncio
import sys
from types import SimpleNamespace

from strelton.ai import ContentPolicy, instrument_ai_client
from strelton.ai import ai as ai_module


def test_late_ai_provider_import_is_instrumented(tmp_path, monkeypatch):
    (tmp_path / "late_ai_provider.py").write_text(
        "def create(**kwargs):\n"
        "    return {'model': 'late-model', 'usage': {'input_tokens': 1, 'output_tokens': 2}}\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setitem(
        ai_module._AI_MODULES, "late_ai_provider", ("late_ai_provider",)
    )
    monkeypatch.setitem(ai_module._DEFAULT_PATHS, "late_ai_provider", ("create",))
    ai_module.instrument_ai_modules({})
    try:
        module = __import__("late_ai_provider")
        assert getattr(module.create, "__strelton_ai__", False) is True
    finally:
        sys.modules.pop("late_ai_provider", None)


def test_anthropic_content_and_usage_shapes():
    events = []

    class Block:
        def __init__(self, text):
            self.text = text

    response = SimpleNamespace(
        model="claude-test",
        content=[Block("hello "), Block("world")],
        usage=SimpleNamespace(input_tokens=7, output_tokens=3),
        stop_reason="end_turn",
    )
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))
    instrument_ai_client(
        client,
        "anthropic",
        handler=events.append,
        content_policy=ContentPolicy(enabled=True, fields=("completion",)),
    )
    client.messages.create(model="claude-test", messages=[])
    event = events[-1]
    assert event["completion"] == "hello world"
    assert event["input_tokens"] == 7
    assert event["output_tokens"] == 3
    assert event["finish_reason"] == "end_turn"


def test_gemini_content_usage_and_finish_reason_shapes():
    events = []
    response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(text="gemini "), SimpleNamespace(text="reply")]
                ),
                finish_reason="STOP",
            )
        ],
        usage_metadata=SimpleNamespace(
            prompt_token_count=11,
            candidates_token_count=5,
        ),
    )
    client = SimpleNamespace(
        models=SimpleNamespace(generate_content=lambda **kwargs: response)
    )
    instrument_ai_client(
        client,
        "google",
        handler=events.append,
        content_policy=ContentPolicy(enabled=True, fields=("completion",)),
    )
    client.models.generate_content(model="gemini-test", contents=[])
    event = events[-1]
    assert event["completion"] == "gemini reply"
    assert event["input_tokens"] == 11
    assert event["output_tokens"] == 5
    assert event["finish_reason"] == "STOP"


def test_langchain_handler_records_chain_llm_tool_and_span():
    from strelton.ai.langchain import StreltonLangChainHandler
    from strelton.observability.tracing import configure_tracing, set_span_sink

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    handler = StreltonLangChainHandler(events.append)
    try:
        handler.on_chain_start({"name": "agent_chain"}, {"q": "x"}, run_id="c1")
        handler.on_chain_end({"answer": "y"}, run_id="c1")
        handler.on_chat_model_start({"name": "ChatOpenAI"}, [], run_id="l1")
        handler.on_llm_end(
            SimpleNamespace(
                llm_output={
                    "token_usage": {"prompt_tokens": 4, "completion_tokens": 2}
                }
            ),
            run_id="l1",
        )
        handler.on_tool_start({"name": "search"}, "query", run_id="t1")
        handler.on_tool_error(RuntimeError("tool down"), run_id="t1")
    finally:
        set_span_sink(None)
    assert [event["kind"] for event in events] == ["chain", "llm", "tool"]
    assert events[1]["input_tokens"] == 4
    assert events[1]["output_tokens"] == 2
    assert events[2]["status"] == "error"
    assert spans[0]["op"] == "ai.chain"
    assert spans[1]["attributes"]["gen_ai.usage.input_tokens"] == 4
    assert spans[2]["status"] == "error"


def test_langchain_manager_patch_is_idempotent():
    from strelton.ai.langchain import (
        StreltonLangChainHandler,
        instrument_langchain,
    )

    class Manager:
        def __init__(self, handlers=None):
            self.handlers = list(handlers or [])
            self.inheritable_handlers = list(self.handlers)

    manager_module = SimpleNamespace(
        BaseCallbackManager=Manager,
        CallbackManager=Manager,
        AsyncCallbackManager=Manager,
    )
    handler = StreltonLangChainHandler()
    assert instrument_langchain(handler, manager=manager_module) == [
        "BaseCallbackManager"
    ]
    instance = Manager()
    assert handler in instance.handlers
    assert handler in instance.inheritable_handlers
    assert instrument_langchain(handler, manager=manager_module) == []


def test_handler_registered_after_patching_still_attaches():
    from strelton.ai import langchain as langchain_module
    from strelton.ai.langchain import (
        StreltonLangChainHandler,
        instrument_langchain,
    )

    class Manager:
        def __init__(self, handlers=None):
            self.handlers = list(handlers or [])
            self.inheritable_handlers = list(self.handlers)

    manager_module = SimpleNamespace(BaseCallbackManager=Manager)
    first = StreltonLangChainHandler()
    instrument_langchain(first, manager=manager_module)

    late = StreltonLangChainHandler()
    assert instrument_langchain(late, manager=manager_module) == []

    instance = Manager()
    assert first in instance.handlers
    assert late in instance.handlers
    assert late in instance.inheritable_handlers

    instrument_langchain(manager=manager_module)
    registered = list(langchain_module._HANDLERS)
    instrument_langchain(manager=manager_module)
    assert registered == langchain_module._HANDLERS


def test_vector_store_class_instrumentation_and_idempotence():
    from strelton.ai.vector_stores import (
        VectorStoreTelemetry,
        install_vector_store_instrumentation,
    )

    class QdrantClient:
        def search(self, collection_name, query_vector):
            return [{"id": 1}, {"id": 2}, {"id": 3}]

    module = SimpleNamespace(QdrantClient=QdrantClient)
    telemetry = VectorStoreTelemetry()
    patched = install_vector_store_instrumentation(
        {"qdrant_client": module}, telemetry=telemetry
    )
    assert "qdrant_client.QdrantClient.search" in patched
    assert QdrantClient().search("docs", [0.1]) == [
        {"id": 1},
        {"id": 2},
        {"id": 3},
    ]
    summary = telemetry.summary()
    assert summary["calls"] == 1
    assert summary["stores"] == {"qdrant": 1}
    assert summary["result_count"] == 3
    assert (
        install_vector_store_instrumentation(
            {"qdrant_client": module}, telemetry=telemetry
        )
        == []
    )


def test_llamaindex_dispatcher_instrumentation_and_idempotence():
    from strelton.ai.llamaindex import (
        StreltonLlamaIndexHandler,
        instrument_llamaindex,
    )
    from strelton.observability.tracing import configure_tracing, set_span_sink

    class Dispatcher:
        def __init__(self):
            self.handlers = []

        def add_event_handler(self, handler):
            self.handlers.append(handler)

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    dispatcher = Dispatcher()
    handler = StreltonLlamaIndexHandler(events.append)
    try:
        assert instrument_llamaindex(handler, dispatcher=dispatcher) == ["Dispatcher"]
        start = type("LLMCompletionStartEvent", (), {})()
        start.span_id = "s1"
        dispatcher.handlers[0].handle(start)
        end = type("LLMCompletionEndEvent", (), {})()
        end.span_id = "s1"
        end.response = SimpleNamespace(
            raw=SimpleNamespace(
                usage=SimpleNamespace(prompt_tokens=5, completion_tokens=2)
            )
        )
        dispatcher.handlers[0].handle(end)
    finally:
        set_span_sink(None)
    assert events[-1]["framework"] == "llamaindex"
    assert events[-1]["kind"] == "LLMCompletion"
    assert events[-1]["input_tokens"] == 5
    assert events[-1]["output_tokens"] == 2
    assert spans[-1]["op"] == "ai.llamaindex"
    assert instrument_llamaindex(handler, dispatcher=dispatcher) == []


def test_llamaindex_handler_registered_after_patching_still_attaches():
    from strelton.ai.llamaindex import (
        StreltonLlamaIndexHandler,
        instrument_llamaindex,
    )

    class Dispatcher:
        def __init__(self):
            self.handlers = []

        def add_event_handler(self, handler):
            self.handlers.append(handler)

    dispatcher = Dispatcher()
    first = StreltonLlamaIndexHandler()
    instrument_llamaindex(first, dispatcher=dispatcher)

    late = StreltonLlamaIndexHandler()
    assert instrument_llamaindex(late, dispatcher=dispatcher) == ["Dispatcher"]
    assert dispatcher.handlers == [first, late]


def test_agent_framework_auto_instrumentation_and_idempotence():
    from strelton.ai.agent_frameworks import instrument_agent_frameworks
    from strelton.observability.tracing import configure_tracing, set_span_sink

    class Crew:
        def kickoff(self, inputs):
            return "crew-ok"

    class Agent:
        async def run(self, prompt):
            return "agent-ok"

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = instrument_agent_frameworks(
            {
                "crewai": SimpleNamespace(Crew=Crew),
                "pydantic_ai": SimpleNamespace(Agent=Agent),
            },
            handler=events.append,
        )
        assert "crewai.Crew.kickoff" in patched
        assert "pydantic_ai.Agent.run" in patched
        assert Crew().kickoff({}) == "crew-ok"
        assert asyncio.run(Agent().run("prompt")) == "agent-ok"
    finally:
        set_span_sink(None)
    assert [event["framework"] for event in events] == ["crewai", "pydantic_ai"]
    assert [span["op"] for span in spans] == ["ai.agent", "ai.agent"]
    assert (
        instrument_agent_frameworks(
            {
                "crewai": SimpleNamespace(Crew=Crew),
                "pydantic_ai": SimpleNamespace(Agent=Agent),
            },
            handler=events.append,
        )
        == []
    )


def test_late_agent_framework_handler_joins_instead_of_replacing():
    from strelton.ai.agent_frameworks import instrument_agent_frameworks
    from strelton.observability.tracing import configure_tracing, set_span_sink

    class Crew:
        def kickoff(self, inputs):
            return "crew-ok"

    first, second = [], []

    def exploding(event):
        raise RuntimeError("subscriber exploded")

    configure_tracing(True, 1.0)
    set_span_sink(lambda span: None)
    try:
        module = SimpleNamespace(Crew=Crew)
        assert instrument_agent_frameworks({"crewai": module}, handler=first.append) != []
        assert instrument_agent_frameworks({"crewai": module}, handler=second.append) == []
        assert instrument_agent_frameworks({"crewai": module}, handler=exploding) == []
        assert Crew().kickoff({}) == "crew-ok"
    finally:
        set_span_sink(None)
    assert [event["kind"] for event in first] == ["kickoff"]
    assert [event["kind"] for event in second] == ["kickoff"]


def test_repeated_init_does_not_multiply_agent_framework_delivery():
    import strelton
    from strelton.ai.agent_frameworks import instrument_agent_frameworks
    from strelton.observability.tracing import configure_tracing, set_span_sink

    class Crew:
        def kickoff(self, inputs):
            return "crew-ok"

    events: list[dict[str, object]] = []
    dsn = "https://bra_test_" + "f" * 24 + "@localhost/1"
    for _ in range(3):
        strelton.init(dsn=dsn, dry_run=True, handler=events.append)
        instrument_agent_frameworks({"crewai": SimpleNamespace(Crew=Crew)}, handler=events.append)
        strelton.close(0.5)

    configure_tracing(True, 1.0)
    set_span_sink(lambda span: None)
    try:
        assert Crew().kickoff({}) == "crew-ok"
    finally:
        set_span_sink(None)
    assert len(events) == 1


def test_default_price_table_and_versioned_models():
    from strelton.ai import Price, PriceTable

    table = PriceTable.with_defaults()
    assert table.estimate("openai", "gpt-4o", 1_000_000, 1_000_000) == 12.5
    assert table.estimate("openai", "gpt-4o-2024-08-06", 1_000_000, 0) == 2.5
    assert table.estimate("openai", "gpt-4o-mini", 1_000_000, 0) == 0.15
    assert table.estimate("unknown", "model", 1, 1) is None
    table.set("openai", "gpt-4o", Price(1.0, 2.0))
    assert table.estimate("openai", "gpt-4o", 1_000_000, 1_000_000) == 3.0


def test_ai_module_instrumentation_estimates_cost_and_emits_events():
    from strelton.ai import PriceTable
    from strelton.ai.ai import instrument_ai_modules

    class Completions:
        def create(self, **kwargs):
            return SimpleNamespace(
                model="gpt-4o",
                usage=SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=0),
            )

    module = SimpleNamespace(
        chat=SimpleNamespace(completions=Completions())
    )
    events = []
    wrapped = instrument_ai_modules(
        {"openai": module},
        price_table=PriceTable.with_defaults(),
        handler=events.append,
    )
    assert "chat.completions.create" in wrapped
    module.chat.completions.create(model="gpt-4o")
    assert events[-1]["estimated_cost"] == 2.5
    assert events[-1]["input_tokens"] == 1_000_000


def test_weaviate_query_and_data_instrumentation():
    from strelton.ai.vector_stores import (
        VectorStoreTelemetry,
        install_vector_store_instrumentation,
    )

    class QueryCollection:
        def near_vector(self, **kwargs):
            return SimpleNamespace(objects=[{"id": 1}, {"id": 2}])

    class DataCollection:
        def insert(self, **kwargs):
            return "uuid-1"

    telemetry = VectorStoreTelemetry()
    patched = install_vector_store_instrumentation(
        {
            "weaviate.collections.query": SimpleNamespace(
                _QueryCollection=QueryCollection
            ),
            "weaviate.collections.data.sync": SimpleNamespace(
                _DataCollection=DataCollection
            ),
        },
        telemetry=telemetry,
    )
    assert "weaviate.collections.query._QueryCollection.near_vector" in patched
    assert "weaviate.collections.data.sync._DataCollection.insert" in patched
    result = QueryCollection().near_vector()
    assert result.objects == [{"id": 1}, {"id": 2}]
    DataCollection().insert()
    summary = telemetry.summary()
    assert summary["calls"] == 2
    assert summary["stores"] == {"weaviate": 2}
    assert summary["result_count"] == 2
