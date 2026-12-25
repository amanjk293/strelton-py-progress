import asyncio
import json

from strelton.integrations.db import instrument_async_redis, instrument_redis
from strelton.observability.tracing import configure_tracing, set_span_sink


class _Pipeline:
    def __init__(self):
        self.command_stack = []

    def set(self, key, value):
        self.command_stack.append(("SET", key, value))
        return self

    def get(self, key):
        self.command_stack.append(("GET", key))
        return self

    def execute(self):
        return [True, b"value"]


class _Client:
    def pipeline(self, transaction=True):
        return _Pipeline()

    def execute_command(self, *args):
        return "OK"


class _AsyncPipeline(_Pipeline):
    async def execute(self):
        return [True, b"value"]


class _AsyncClient(_Client):
    def pipeline(self, transaction=True):
        return _AsyncPipeline()

    async def execute_command(self, *args):
        return "OK"


def _spans():
    spans: list[dict] = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    return spans


def test_pipeline_execute_emits_one_span_without_values():
    spans = _spans()
    try:
        pipeline = instrument_redis(_Client(), target="cache").pipeline()
        pipeline.set("token", "sk-live-abcdef1234567890")
        pipeline.get("token")
        assert pipeline.execute() == [True, b"value"]
    finally:
        set_span_sink(None)
    assert len(spans) == 1
    span = spans[0]
    assert span["attributes"]["db.system"] == "redis"
    assert span["attributes"]["db.operation"] == "pipeline"
    assert span["attributes"]["db.statement"] == "pipeline"
    assert span["attributes"]["db.pipeline.commands"] == 2
    assert "sk-live" not in json.dumps(span)


def test_async_pipeline_execute_emits_one_span():
    spans = _spans()
    try:
        pipeline = instrument_async_redis(_AsyncClient()).pipeline()
        pipeline.set("key", "value")
        assert asyncio.run(pipeline.execute()) == [True, b"value"]
    finally:
        set_span_sink(None)
    assert [span["attributes"]["db.pipeline.commands"] for span in spans] == [1]


def test_pipeline_without_a_command_stack_is_still_labelled():
    spans = _spans()

    class Opaque:
        def execute(self):
            return []

    try:
        from strelton.integrations.db import _RedisPipelineProxy

        assert _RedisPipelineProxy(Opaque(), None).execute() == []
    finally:
        set_span_sink(None)
    assert [span["attributes"]["db.statement"] for span in spans] == ["pipeline"]
    assert "db.pipeline.commands" not in spans[0]["attributes"]
