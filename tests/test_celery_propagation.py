from __future__ import annotations

from typing import Any

import pytest

celery = pytest.importorskip("celery")


def _app(name: str) -> Any:
    app = celery.Celery(name, broker="memory://", backend="cache+memory://")
    app.conf.task_always_eager = False
    return app


def test_apply_async_carries_the_producer_trace_context():
    from strelton.integrations import celery_integration
    from strelton.observability.tracing import configure_tracing, start_transaction

    app = _app("propagation")

    @app.task(name="propagation.work")
    def work() -> str:
        return "ok"

    celery_integration.instrument_celery(app, tracing=False)
    configure_tracing(True)
    try:
        with start_transaction("producer", op="test") as span:
            work.apply_async()
        message = app.connection_for_write().channel().queues["celery"].get_nowait()
    finally:
        configure_tracing(False)
    traceparent = message["headers"]["traceparent"]
    assert traceparent == f"00-{span.trace_id}-{span.span_id}-01", (
        "the producer's span id must travel with the message"
    )


def test_worker_span_continues_the_producer_trace():
    from strelton.integrations.celery_integration import CeleryInstrumentation
    from strelton.observability.tracing import (
        capture_trace_context,
        configure_tracing,
        start_transaction,
    )

    app = _app("continuation")

    @app.task(name="continuation.work")
    def work() -> str:
        return "ok"

    configure_tracing(True)
    try:
        with start_transaction("producer", op="test") as producer:
            headers = capture_trace_context().to_headers()
        work.request.update(headers=headers)
        instrumentation = CeleryInstrumentation(tracing=True)
        state = instrumentation.before(work, "task-1")
        instrumentation.after(work, "task-1", state_name="SUCCESS")
    finally:
        configure_tracing(False)
    assert state is not None and state.span is not None
    assert state.span.trace_id == producer.trace_id, (
        "the worker span must join the producer trace"
    )
    assert state.span.parent_span_id == producer.span_id


def test_second_install_celery_with_a_new_handler_joins_instead_of_being_dropped():
    from strelton.integrations import celery_integration

    first: list[dict[str, Any]] = []
    late: list[dict[str, Any]] = []
    celery_integration.install_celery(handler=first.append, tracing=False)
    celery_integration.install_celery(handler=late.append, tracing=False)

    instrumentation = celery_integration._HANDLERS.dispatcher("celery")
    instrumentation(
        {"type": "celery", "task": "work", "status": "ok", "duration_ms": 1.0}
    )
    assert len(first) == 1
    assert len(late) == 1
    registered = celery_integration._HANDLERS.handlers("celery")
    assert first.append in registered and late.append in registered
