import pytest

pytest.importorskip("dagster")

import dagster

from strelton.integrations.orchestration_auto import (
    install_orchestration_instrumentation,
)
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_dagster_job_success_and_failure_events():
    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        install_orchestration_instrumentation(handler=events.append)

        @dagster.op
        def good_op():
            return 1

        @dagster.job
        def good_job():
            good_op()

        result = good_job.execute_in_process()
        assert result.success
        assert events[-1]["kind"] == "dagster"
        assert events[-1]["task"] == "good_op"
        assert events[-1]["state"] == "success"
        assert [span["op"] for span in spans].count("orchestration") == 1

        @dagster.op
        def bad_op():
            raise ValueError("bad op")

        @dagster.job
        def bad_job():
            bad_op()

        failed = bad_job.execute_in_process(raise_on_error=False)
        assert not failed.success
        assert events[-1]["kind"] == "dagster"
        assert events[-1]["task"] == "bad_op"
        assert events[-1]["state"] == "failed"
        assert events[-1]["error_type"] == "ValueError"
    finally:
        set_span_sink(None)
