import asyncio
from types import SimpleNamespace

from strelton.integrations.orchestration_auto import (
    install_orchestration_instrumentation,
)
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_airflow_and_temporal_auto_instrumentation():
    class BaseOperator:
        def execute(self, context):
            return "airflow-ok"

    class Client:
        async def start_workflow(self, name):
            return "temporal-ok"

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = install_orchestration_instrumentation(
            {
                "airflow.models.baseoperator": SimpleNamespace(
                    BaseOperator=BaseOperator
                ),
                "temporalio.client": SimpleNamespace(Client=Client),
            },
            handler=events.append,
        )
        assert "airflow.models.baseoperator.BaseOperator.execute" in patched
        assert "temporalio.client.Client.start_workflow" in patched
        assert BaseOperator().execute({}) == "airflow-ok"
        assert asyncio.run(Client().start_workflow("wf")) == "temporal-ok"
    finally:
        set_span_sink(None)
    assert [event["kind"] for event in events] == ["airflow", "temporal"]
    assert [event["state"] for event in events] == ["success", "success"]
    assert [span["op"] for span in spans] == ["orchestration", "orchestration"]
    assert (
        install_orchestration_instrumentation(
            {
                "airflow.models.baseoperator": SimpleNamespace(
                    BaseOperator=BaseOperator
                ),
                "temporalio.client": SimpleNamespace(Client=Client),
            },
            handler=events.append,
        )
        == []
    )


def test_late_orchestration_handler_joins_and_cannot_break_the_task():
    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    first, late = [], []

    class BaseOperator:
        def execute(self, context):
            return "airflow-ok"

    def exploding(event):
        raise RuntimeError("subscriber exploded")

    modules = {
        "airflow.models.baseoperator": SimpleNamespace(BaseOperator=BaseOperator)
    }
    try:
        assert install_orchestration_instrumentation(modules, handler=first.append) != []
        assert install_orchestration_instrumentation(modules, handler=late.append) == []
        assert install_orchestration_instrumentation(modules, handler=exploding) == []
        assert BaseOperator().execute({}) == "airflow-ok"
    finally:
        set_span_sink(None)
    assert [event["kind"] for event in first] == ["airflow"]
    assert [event["kind"] for event in late] == ["airflow"]


def test_airflow_is_patched_through_the_sdk_module_before_the_deprecated_one():
    class BaseOperator:
        def execute(self, context):
            return "airflow-ok"

    sdk = SimpleNamespace(BaseOperator=BaseOperator)

    class LegacyOperator:
        def execute(self, context):
            return "legacy-ok"

    patched = install_orchestration_instrumentation(
        {
            "airflow.sdk.bases.operator": sdk,
            "airflow.models.baseoperator": SimpleNamespace(BaseOperator=LegacyOperator),
        }
    )
    assert patched[0] == "airflow.sdk.bases.operator.BaseOperator.execute"
