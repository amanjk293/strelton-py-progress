from __future__ import annotations

import io
import threading
from typing import Any

import pytest

import strelton


def _wsgi_call(app: Any, path: str) -> int:
    from wsgiref.util import setup_testing_defaults

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "wsgi.input": io.BytesIO(b""),
    }
    setup_testing_defaults(environ)
    status: dict[str, str] = {}

    def start_response(value: str, headers: list[tuple[str, str]], exc_info: Any = None) -> None:
        status["value"] = value

    body = b"".join(app(environ, start_response))
    assert body is not None
    return int(status["value"].split()[0])


def test_concurrent_flask_requests_do_not_share_request_scope() -> None:
    flask = pytest.importorskip("flask")
    from strelton.integrations.frameworks import flask_instrument

    app = flask.Flask(__name__)
    barrier = threading.Barrier(8, timeout=5)
    events: list[dict[str, Any]] = []
    errors: list[BaseException] = []

    @app.route("/work/<name>")
    def work(name: str) -> str:
        strelton.set_user({"id": name, "email": f"{name}@example.com"})
        strelton.set_tenant(name, name=f"Tenant {name}")
        barrier.wait()
        strelton.capture_message(f"request-{name}")
        return name

    instrumented = flask_instrument(app, handler=events.append, tracing=False)
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=False,
        default_integrations=False,
    )
    try:

        def request(name: str) -> None:
            try:
                assert _wsgi_call(instrumented, f"/work/{name}") == 200
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=request, args=(f"user-{index}",)) for index in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert not errors
        assert all(not thread.is_alive() for thread in threads)
    finally:
        strelton.close(1.0)

    messages = [event for event in events if event.get("message", "").startswith("request-")]
    assert len(messages) == 8
    for event in messages:
        name = event["message"].removeprefix("request-")
        assert event["user"]["id"] == name
        assert event["tags"]["tenant_id"] == name
        assert event["contexts"]["tenant"]["name"] == f"Tenant {name}"
