from __future__ import annotations

import asyncio
import inspect
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import strelton

ROOT = Path(__file__).resolve().parents[1]
DSN = "https://bra_pub_test@localhost/1"


@pytest.fixture(autouse=True)
def reset_sdk() -> Any:
    strelton.close(0.1)
    yield
    strelton.close(0.1)


def start(handler: Any, **options: Any) -> bool:
    return strelton.init(
        dsn=DSN,
        environment="test",
        release="tests",
        dry_run=True,
        handler=handler,
        **options,
    )


def test_public_exports_resolve() -> None:
    missing = [name for name in strelton.__all__ if not hasattr(strelton, name)]
    assert missing == []


def test_version_and_metadata() -> None:
    text = (ROOT / "packages" / "strelton" / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    assert f'version = "{strelton.__version__}"' in text
    assert (
        'description = "Pure-Python observability SDK for applications, jobs and AI/ML workloads."'
        in text
    )
    for version in ("3.11", "3.12", "3.13", "3.14", "3.15"):
        assert f'"Programming Language :: Python :: {version}"' in text
    for framework in ("Django", "FastAPI", "Flask", "Matplotlib"):
        assert f'"Framework :: {framework}"' in text


def test_initialise_and_capture_message() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True
    assert strelton.is_initialized() is True

    event_id = strelton.capture_message("hello", severity="info")
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["event_type"] == "message"
    assert events[-1]["message"] == "hello"
    assert strelton.flush(1.0) is True


def test_capture_exception() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    try:
        _ = 1 / 0
    except ZeroDivisionError as exc:
        event_id = strelton.capture_exception(exc)

    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["event_type"] == "exception"
    assert events[-1]["type"] == "ZeroDivisionError"
    assert "division by zero" in events[-1]["message"]


def test_capture_exception_accepts_exc_info_and_exception_tuples() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    try:
        raise ValueError("bad value")
    except ValueError:
        info = sys.exc_info()

    event_id = strelton.capture_exception(info)
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["type"] == "ValueError"
    assert "bad value" in events[-1]["message"]

    event_id = strelton.capture_exception((ValueError, ValueError("tuple value")))
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["type"] == "ValueError"
    assert "tuple value" in events[-1]["message"]

    event_id = strelton.capture_exception((ValueError,))
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["type"] == "ValueError"

    with pytest.raises(TypeError):
        strelton.capture_exception(("not an exception",))


def test_capture_event() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    event_id = strelton.capture_event(
        {
            "type": "deployment",
            "event_type": "deployment",
            "message": "checkout v2",
            "level": "info",
        }
    )
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["event_type"] == "deployment"
    assert events[-1]["message"] == "checkout v2"


def test_structured_log() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    event_id = strelton.logger.info("request handled", attributes={"route": "/users"})
    assert isinstance(event_id, str)
    assert event_id
    assert events[-1]["event_type"] == "log"
    assert events[-1]["attributes"] == {"route": "/users"}


def test_tracing() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append, tracing=True, traces_sample_rate=1.0) is True

    with strelton.start_transaction(
        "GET /users", op="http.server"
    ), strelton.start_span("db.query", op="db") as span:
        span.set_attribute("db.system", "sqlite")

    assert strelton.flush(1.0) is True
    spans = [event for event in events if event.get("event_type") == "span"]
    assert {event["name"] for event in spans} == {"GET /users", "db.query"}
    assert any(event.get("trace_id") for event in spans)


def test_metrics() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    strelton.metrics.count("requests", 1, attributes={"route": "/users"})
    strelton.metrics.gauge("queue_depth", 3)
    strelton.metrics.distribution("latency", 12.5, unit="ms")
    strelton.metrics.timing("db.query", 4.2, unit="ms")

    metrics = [event for event in events if event.get("event_type") == "metric"]
    assert {event["name"] for event in metrics} == {
        "requests",
        "queue_depth",
        "latency",
        "db.query",
    }


def test_monitor() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True

    with strelton.monitor("nightly-etl", schedule="0 2 * * *"):
        pass

    statuses = [
        event["status"] for event in events if event.get("event_type") == "job"
    ]
    assert statuses == ["in_progress", "ok"]


def test_redaction() -> None:
    assert strelton.redact({"password": "secret", "ok": "yes"}) == {
        "password": "[Filtered]",
        "ok": "yes",
    }


def test_ai_instrumentation() -> None:
    from strelton.ai import instrument_ai_client

    class Completions:
        def create(self, **kwargs: Any) -> dict[str, Any]:
            return {
                "model": kwargs["model"],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                "choices": [
                    {"message": {"content": "ok"}, "finish_reason": "stop"}
                ],
            }

    class Chat:
        completions = Completions()

    class Client:
        chat = Chat()

    events: list[dict[str, Any]] = []
    assert start(events.append, tracing=True, traces_sample_rate=1.0) is True

    client = Client()
    wrapped = instrument_ai_client(client, provider="openai")
    assert wrapped == ["chat.completions.create"]
    result = client.chat.completions.create(
        model="demo", messages=[{"role": "user", "content": "hi"}]
    )
    assert result["model"] == "demo"

    assert strelton.flush(1.0) is True
    spans = [event for event in events if event.get("op") == "ai"]
    assert spans
    assert spans[-1]["attributes"]["gen_ai.system"] == "openai"


def test_training_run() -> None:
    from strelton.ai.training_runs import training_run

    captured: list[dict[str, Any]] = []
    with training_run("run-1", "pytorch", handler=captured.append) as run:
        run.step(12.5, samples=32)
        run.checkpoint(200.0)

    assert captured[-1]["steps"] == 1
    assert captured[-1]["samples"] == 32
    assert captured[-1]["checkpoints"] == 1
    assert captured[-1]["status"] == "ok"


def test_cli_help() -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "packages")
    result = subprocess.run(
        [sys.executable, "-m", "strelton", "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "doctor" in result.stdout
    assert "manifest" in result.stdout


def test_public_optional_argument_surface_is_safe() -> None:
    events: list[dict[str, Any]] = []
    assert start(events.append) is True
    skipped = {
        "capture_exception",
        "close",
        "flush_async",
        "init",
        "start_span",
        "start_transaction",
    }
    try:
        for name in strelton.__all__:
            value = getattr(strelton, name, None)
            if not callable(value) or name in skipped:
                continue
            try:
                signature = inspect.signature(value)
            except (TypeError, ValueError):
                continue
            required = [
                parameter
                for parameter in signature.parameters.values()
                if parameter.default is parameter.empty
                and parameter.kind
                in (
                    parameter.POSITIONAL_ONLY,
                    parameter.POSITIONAL_OR_KEYWORD,
                    parameter.KEYWORD_ONLY,
                )
            ]
            if required:
                continue
            value()

        assert asyncio.run(strelton.flush_async(0.5)) is True
        assert strelton.capture_exception(ValueError("surface")) is not None
        strelton.start_span("surface").finish()
        strelton.start_transaction("surface").finish()
        with strelton.process_session("surface"):
            pass
        with strelton.request_session("surface"):
            pass
        with strelton.consent_scope(("errors",)):
            pass
        with strelton.isolation():
            pass
        with strelton.isolation_scope():
            pass
        with strelton.new_scope():
            pass
        with strelton.scope():
            pass
        strelton.set_organization("org")
    finally:
        strelton.close(0.1)
