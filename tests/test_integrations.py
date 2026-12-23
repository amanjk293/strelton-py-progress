import types

import pytest

import strelton
from strelton import MemoryTransport


def _flask_app():
    from flask import Flask

    app = Flask(__name__)
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.route("/boom")
    def boom():
        raise ValueError("flask exploded")

    return app


def test_flask_unhandled_marked_unhandled_and_request_captured():
    t = MemoryTransport()
    client = strelton.init(transport=t, environment="test")
    app = _flask_app()
    strelton.integrations.init_flask(app, client)
    resp = app.test_client().get("/boom?x=1", headers={"X-Trace": "abc"})
    assert resp.status_code == 500
    assert len(t.events) == 1
    ev = t.events[0]
    assert ev["exception"]["values"][-1]["mechanism"]["handled"] is False
    assert ev["request"]["method"] == "GET"
    assert ev["request"]["url"].endswith("/boom?x=1")
    assert ev["request"]["headers"].get("X-Trace") == "abc"
    # no duplicated request field keys
    assert len(ev["request"]) == len(set(ev["request"]))


def test_fastapi_unhandled_marked_unhandled_and_request_captured():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    t = MemoryTransport()
    client = strelton.init(transport=t, environment="test")
    app = FastAPI()

    @app.get("/boom")
    async def boom():
        raise ValueError("fastapi exploded")

    strelton.integrations.init_fastapi(app, client)
    tc = TestClient(app, raise_server_exceptions=False)
    resp = tc.get("/boom?y=2", headers={"X-Trace": "xyz"})
    assert resp.status_code == 500
    assert len(t.events) == 1
    ev = t.events[0]
    assert ev["exception"]["values"][-1]["mechanism"]["handled"] is False
    assert ev["request"]["method"] == "GET"
    assert "/boom" in ev["request"]["url"]
    hdrs = {k.lower(): v for k, v in ev["request"]["headers"].items()}
    assert hdrs.get("x-trace") == "xyz"


def test_django_middleware_captures_escape():
    t = MemoryTransport()
    client = strelton.init(transport=t, environment="test")

    class FakeRequest:
        method = "GET"
        path = "/django-boom"
        META = {"QUERY_STRING": "a=1"}
        GET = {"a": "1"}
        headers = {"X-Trace": "d1"}

        def build_absolute_uri(self):
            return "http://testserver/django-boom?a=1"

    def get_response(request):
        raise ValueError("django exploded")

    mw = strelton.integrations.StreltonMiddleware(get_response)
    with pytest.raises(ValueError):
        mw(FakeRequest())
    assert len(t.events) == 1
    ev = t.events[0]
    assert ev["exception"]["values"][-1]["mechanism"]["handled"] is False
    assert ev["request"]["path"] == "/django-boom"


def test_celery_task_failure_signal():
    from celery import Celery, signals

    t = MemoryTransport()
    client = strelton.init(transport=t, environment="test")
    app = Celery("t", broker="memory://")
    strelton.integrations.init_celery(app, client)

    class FakeTask:
        name = "tasks.add"

    signals.task_failure.send(
        sender=FakeTask, task_id="tid-1", exception=ValueError("celery exploded"),
        args=[1, 2], kwargs={}, traceback=None, einfo=None,
    )
    assert len(t.events) == 1
    ev = t.events[0]
    assert ev["exception"]["values"][-1]["mechanism"]["handled"] is False
    assert ev["tags"]["celery.task"] == "tasks.add"
