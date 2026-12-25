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


@pytest.fixture()
def delivered():
    import strelton

    events: list[dict] = []
    assert strelton.init(
        dsn="https://bra_test_ffffffffffffffffffffffff@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        environment="test",
        release="test",
    )
    try:
        yield events
    finally:
        strelton.close(1.0)
        configure_tracing(False)


def _renders(events):
    return [event for event in events if event.get("op") == "data_app"]


def test_bare_render_reaches_the_transport_without_a_handler(delivered):
    import strelton

    @streamlit_app()
    def page():
        raise RuntimeError("streamlit boom")

    with pytest.raises(RuntimeError):
        page()
    strelton.flush(5.0)
    spans = _renders(delivered)
    assert [span["status"] for span in spans] == ["error"]
    assert spans[0]["name"] == "data_app streamlit page"
    assert any(event.get("type") == "RuntimeError" for event in delivered)


def test_bare_async_render_reaches_the_transport(delivered):
    import strelton

    @gradio_app("handler")
    async def handler():
        raise RuntimeError("gradio boom")

    with pytest.raises(RuntimeError):
        asyncio.run(handler())
    strelton.flush(5.0)
    spans = _renders(delivered)
    assert [span["status"] for span in spans] == ["error"]
    error_types = [event.get("type") for event in delivered]
    assert "RuntimeError" in error_types


def test_render_inside_a_traced_request_is_a_child_span_and_not_reported_twice(delivered):
    import strelton
    from strelton.observability.tracing import start_transaction

    @panel_app()
    def page():
        raise RuntimeError("panel boom")

    with start_transaction("GET /render", op="http.server"), pytest.raises(RuntimeError):
        page()
    strelton.flush(5.0)
    spans = _renders(delivered)
    assert [span["status"] for span in spans] == ["error"]
    assert spans[0]["parent_span_id"] == next(
        span["span_id"] for span in delivered if span.get("op") == "http.server"
    )
    assert not any(event.get("type") == "RuntimeError" for event in delivered)


def test_data_app_runs_even_when_the_handler_raises():
    from strelton.integrations.data_apps import streamlit_app

    def explode(event):
        raise RuntimeError("handler exploded")

    @streamlit_app(name="exploding", handler=explode)
    def page():
        return "rendered"

    assert page() == "rendered"
