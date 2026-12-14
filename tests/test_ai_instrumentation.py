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
