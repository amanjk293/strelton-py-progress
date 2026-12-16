import asyncio
import os

import pytest

os.environ.setdefault("PREFECT_SERVER_ANALYTICS_ENABLED", "false")
os.environ.setdefault("PREFECT_LOGGING_TO_API_ENABLED", "false")
os.environ.setdefault("PREFECT_LOGGING_TO_API_WHEN_MISSING_FLOW", "ignore")
os.environ.setdefault("DO_NOT_TRACK", "1")


def test_real_airflow_base_operator_is_instrumented():
    pytest.importorskip("airflow.sdk.bases.operator")
    from airflow.sdk.bases.operator import BaseOperator

    from strelton.integrations.orchestration_auto import (
        install_orchestration_instrumentation,
    )
    from strelton.observability.tracing import configure_tracing, set_span_sink

    events = []
    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    try:
        patched = install_orchestration_instrumentation(handler=events.append)
        assert "airflow.models.baseoperator.BaseOperator.execute" in patched
        assert getattr(BaseOperator.execute, "__strelton_orchestration__", False)
        with pytest.raises(NotImplementedError):
            BaseOperator(task_id="test").execute({})
    finally:
        set_span_sink(None)
    assert events[-1]["kind"] == "airflow"
    assert events[-1]["state"] == "failed"
    assert events[-1]["error_type"] == "NotImplementedError"


def test_real_temporal_client_methods_are_instrumented():
    pytest.importorskip("temporalio.client")
    from temporalio.client import Client

    from strelton.integrations.orchestration_auto import (
        install_orchestration_instrumentation,
    )
    from strelton.observability.tracing import configure_tracing, set_span_sink

    events = []
    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    try:
        patched = install_orchestration_instrumentation(handler=events.append)
        assert "temporalio.client.Client.start_workflow" in patched
        assert "temporalio.client.Client.execute_workflow" in patched
        assert getattr(Client.start_workflow, "__strelton_orchestration__", False)
        assert getattr(Client.execute_workflow, "__strelton_orchestration__", False)
        client = object.__new__(Client)
        with pytest.raises(AttributeError):
            asyncio.run(
                Client.start_workflow(client, "workflow", id="1", task_queue="q")
            )
    finally:
        set_span_sink(None)
    assert events[-1]["kind"] == "temporal"
    assert events[-1]["state"] == "failed"
    assert events[-1]["error_type"] == "AttributeError"


def test_real_prefect_task_call_is_instrumented():
    pytest.importorskip("prefect.tasks")
    from prefect.tasks import Task

    from strelton.integrations.orchestration_auto import (
        install_orchestration_instrumentation,
    )
    from strelton.observability.tracing import configure_tracing, set_span_sink

    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    try:
        patched = install_orchestration_instrumentation(handler=lambda event: None)
        assert "prefect.tasks.Task.__call__" in patched
        assert getattr(Task.__call__, "__strelton_orchestration__", False)
    finally:
        set_span_sink(None)
