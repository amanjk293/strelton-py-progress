from __future__ import annotations

import asyncio
import inspect
import time

import pytest

from strelton.integrations.data_apps import (
    dash_app,
    gradio_app,
    instrument_data_app,
    panel_app,
    streamlit_app,
)
from strelton.observability.tracing import configure_tracing


@pytest.fixture()
def spans():
    collected: list[dict] = []
    configure_tracing(True, sink=collected.append)
    yield collected
    configure_tracing(False)


@pytest.mark.parametrize(
    "decorator", [streamlit_app, gradio_app, dash_app, panel_app]
)
def test_async_app_keeps_its_coroutine_shape(decorator, spans):
    events: list[dict] = []

    @decorator("app", handler=events.append)
    async def run():
        await asyncio.sleep(0.01)
        return "rendered"

    assert inspect.iscoroutinefunction(run)
    started = time.perf_counter()
    assert asyncio.run(run()) == "rendered"
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    assert events[0]["status"] == "ok"
    assert events[0]["duration_ms"] >= elapsed_ms - 5
    assert any(span.get("op") == "data_app" for span in spans)


def test_async_app_error_is_reported(spans):
    events: list[dict] = []

    @instrument_data_app("streamlit", "broken", handler=events.append)
    async def run():
        raise ValueError("bad widget")

    with pytest.raises(ValueError):
        asyncio.run(run())
    assert events[0]["status"] == "error"
    assert events[0]["error_type"] == "ValueError"
    span = next(span for span in spans if span.get("op") == "data_app")
    assert span["status"] == "error"
    assert span["name"] == "data_app streamlit broken"


def test_sync_app_keeps_return_value_and_attributes(spans):
    events: list[dict] = []

    @instrument_data_app("panel", handler=events.append)
    def render(rows):
        return rows * 2

    assert render(3) == 6
    assert events[0]["kind"] == "panel"
    assert events[0]["app"] == "render"
    span = next(span for span in spans if span.get("op") == "data_app")
    assert span["attributes"]["data_app.kind"] == "panel"
