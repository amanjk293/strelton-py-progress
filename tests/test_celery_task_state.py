from __future__ import annotations

from typing import Any, ClassVar

from strelton.integrations.celery_integration import (
    CeleryInstrumentation,
    instrument_celery_task,
)


class _Request:
    id = "task-1"
    retries = 0
    headers: ClassVar[dict[str, str]] = {}
    delivery_info: ClassVar[dict[str, str]] = {}


class _FailingTask:
    name = "app.fail"
    request = _Request()

    def run(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")


class _OkTask:
    name = "app.add"
    request = _Request()

    def run(self, left: int, right: int) -> int:
        return left + right


def test_failed_task_reports_failure_state() -> None:
    events: list[dict[str, Any]] = []
    task = instrument_celery_task(_FailingTask(), handler=events.append, tracing=False)
    try:
        task.run()
    except RuntimeError:
        pass
    else:
        raise AssertionError("the wrapped task should re-raise")
    assert len(events) == 1
    event = events[0]
    assert event["status"] == "error"
    assert event["state"] == "FAILURE"
    assert event["error_type"] == "RuntimeError"


def test_successful_task_reports_success_state() -> None:
    events: list[dict[str, Any]] = []
    task = instrument_celery_task(_OkTask(), handler=events.append, tracing=False)
    assert task.run(2, 3) == 5
    assert len(events) == 1
    assert events[0]["status"] == "ok"
    assert events[0]["state"] == "SUCCESS"


def test_after_treats_an_error_as_a_failure_state() -> None:
    events: list[dict[str, Any]] = []
    instrumentation = CeleryInstrumentation(handler=events.append, tracing=False)
    task = _OkTask()
    instrumentation.before(task, "direct-1")
    instrumentation.after(task, "direct-1", error=ValueError("nope"))
    assert events[-1]["status"] == "error"
    assert events[-1]["state"] == "FAILURE"
