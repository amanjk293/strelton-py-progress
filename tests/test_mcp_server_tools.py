from __future__ import annotations

import asyncio
import inspect
import time

import pytest

from strelton.integrations.mcp import MCPServerInstrumentation
from strelton.observability.tracing import configure_tracing, start_transaction


@pytest.fixture()
def spans():
    collected: list[dict] = []
    configure_tracing(True, sink=collected.append)
    yield collected
    configure_tracing(False)


def test_async_tool_stays_a_coroutine_function(spans):
    instrumentation = MCPServerInstrumentation()

    @instrumentation.tool("search")
    async def search(query):
        return f"results for {query}"

    assert inspect.iscoroutinefunction(search), (
        "frameworks decide whether to await a tool with iscoroutinefunction"
    )
    assert asyncio.run(search("q")) == "results for q"


def test_async_tool_error_is_reported_with_real_duration(spans):
    events: list[dict] = []
    instrumentation = MCPServerInstrumentation(handler=events.append)

    @instrumentation.tool("explode")
    async def explode():
        await asyncio.sleep(0.02)
        raise RuntimeError("tool exploded")

    started = time.perf_counter()
    with pytest.raises(RuntimeError):
        asyncio.run(explode())
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    assert len(events) == 1
    assert events[0]["status"] == "error"
    assert events[0]["error_type"] == "RuntimeError"
    assert events[0]["duration_ms"] >= elapsed_ms - 5
    tool_span = next(span for span in spans if span.get("op") == "mcp.server")
    assert tool_span["status"] == "error"
    assert tool_span["name"] == "mcp tool explode"
    assert tool_span["attributes"]["mcp.target"] == "explode"


def test_sync_tool_is_wrapped_without_changing_its_result(spans):
    events: list[dict] = []
    instrumentation = MCPServerInstrumentation(handler=events.append)

    @instrumentation.tool("add")
    def add(a, b):
        return a + b

    with start_transaction("run"):
        assert add(2, 3) == 5
    assert events[0]["status"] == "ok"
    assert events[0]["target"] == "add"


def test_resource_decorator_keeps_async_shape(spans):
    instrumentation = MCPServerInstrumentation()

    @instrumentation.resource("file:///etc/hosts")
    async def read_hosts():
        return "127.0.0.1"

    assert inspect.iscoroutinefunction(read_hosts)
    assert asyncio.run(read_hosts()) == "127.0.0.1"
