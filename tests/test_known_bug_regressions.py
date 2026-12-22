"""End-to-end regressions for the four operator-reported known bugs."""

from __future__ import annotations

import pytest

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


@pytest.fixture()
def captured():
    import strelton

    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="test",
        tracing=False,
    )
    try:
        yield events
    finally:
        strelton.close(2.0)


def _capture(captured: list[dict], exc: BaseException) -> list[dict]:
    import strelton

    strelton.capture_exception(exc)
    return captured


def _frames(events: list[dict]) -> list[dict]:
    frames: list[dict] = []
    for event in events:
        for value in (event.get("exception") or {}).get("values") or []:
            frames.extend((value.get("stacktrace") or {}).get("frames") or [])
    return frames


def _error_events(events: list[dict]) -> list[dict]:
    return [event for event in events if (event.get("exception") or {}).get("values")]


def test_frame_function_names_are_not_redacted(captured):
    def full_dispatch_request():
        raise RuntimeError("boom")

    try:
        full_dispatch_request()
    except RuntimeError as exc:
        _capture(captured, exc)

    names = [frame.get("function") for frame in _frames(captured)]
    assert "full_dispatch_request" in names, names
    assert not [name for name in names if name and "Filtered" in str(name)], names


def test_frames_carry_source_context_by_default(captured):
    def raise_with_source_context():
        raise RuntimeError("need source context")

    try:
        raise_with_source_context()
    except RuntimeError as exc:
        _capture(captured, exc)

    mine = [
        frame
        for frame in _frames(captured)
        if frame.get("function") == "raise_with_source_context"
    ]
    assert mine, _frames(captured)
    frame = mine[-1]
    assert frame.get("context_line", "").strip() == 'raise RuntimeError("need source context")'
    assert frame.get("pre_context")
    assert frame.get("post_context")


def test_source_context_lines_are_redacted(tmp_path, captured):
    import importlib.util

    module_path = tmp_path / "leaky_source_app.py"
    module_path.write_text(
        'API_TOKEN = "ghp_' + "abcdefghijklmnopqrstuvwxyz0123456789" + '"\n'
        "\n"
        "\n"
        "def leaky():\n"
        "    raise RuntimeError(API_TOKEN)\n"
    )
    spec = importlib.util.spec_from_file_location("leaky_source_app", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.leaky()
    except RuntimeError as exc:
        _capture(captured, exc)

    rendered = repr(
        [frame for frame in _frames(captured) if frame.get("module") == "leaky_source_app"]
    )
    assert "ghp_" not in rendered
    assert "abcdefghijklmnopqrstuvwxyz0123456789" not in rendered
    assert "[Filtered]" in rendered


def test_source_context_can_be_disabled_explicitly():
    import strelton

    events: list[dict] = []
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="test",
        tracing=False,
        allow_source_context=False,
    )
    try:

        def no_context_here():
            raise RuntimeError("no source")

        try:
            no_context_here()
        except RuntimeError as exc:
            strelton.capture_exception(exc)
    finally:
        strelton.close(2.0)

    frames = [
        frame for frame in _frames(events) if frame.get("function") == "no_context_here"
    ]
    assert frames
    assert "context_line" not in frames[-1]


def _fresh_flask(app_factory):
    from strelton.integrations import frameworks_auto

    frameworks_auto._DONE.clear()
    frameworks_auto._DISABLED.clear()
    return app_factory()


def test_exception_values_carry_a_mechanism(captured):
    def raise_handled():
        raise RuntimeError("handled by the app")

    try:
        raise_handled()
    except RuntimeError as exc:
        _capture(captured, exc)

    value = _error_events(captured)[0]["exception"]["values"][0]
    assert value["mechanism"] == {
        "type": "manual",
        "handled": True,
        "exception_id": 0,
    }


def test_flask_unhandled_error_is_marked_unhandled(captured):
    from flask import Flask

    def factory():
        app = Flask(__name__)

        @app.route("/boom")
        def boom():
            raise ValueError("kaboom")

        app.test_client().get("/boom")
        return app

    _fresh_flask(factory)

    errors = _error_events(captured)
    assert len(errors) == 1, errors
    assert errors[0]["mechanism"] == {"type": "framework", "handled": False}
    assert errors[0]["exception"]["values"][0]["mechanism"]["handled"] is False


def test_request_fields_are_not_duplicated_at_top_level(captured):
    from flask import Flask

    def factory():
        app = Flask(__name__)

        @app.route("/dup")
        def dup():
            raise ValueError("dup")

        app.test_client().get("/dup?token=abc&page=2")
        return app

    _fresh_flask(factory)

    event = _error_events(captured)[0]
    request = event["request"]
    assert request["query"]
    assert request["headers"]
    assert request["client_ip"]
    for key in ("query", "headers", "client_ip", "body"):
        assert key not in event, (key, sorted(event))


def test_asyncio_loop_created_after_init_is_hooked(captured):
    import asyncio

    def callback_that_raises() -> None:
        raise TimeoutError("asyncio callback failure")

    async def main() -> None:
        asyncio.get_running_loop().call_soon(callback_that_raises)
        await asyncio.sleep(0.05)

    asyncio.run(main())

    errors = [event for event in captured if event.get("exception")]
    assert len(errors) == 1
    assert errors[0]["mechanism"] == {"type": "asyncio", "handled": False}
    values = errors[0]["exception"]["values"]
    assert values[0]["type"] == "TimeoutError"
    functions = [
        frame["function"] for frame in values[0]["stacktrace"]["frames"]
    ]
    assert "callback_that_raises" in functions


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_rethrown_thread_exception_is_reported_once(captured):
    import threading

    box: list[BaseException] = []

    def worker() -> None:
        try:
            raise RuntimeError("thread failure")
        except RuntimeError as exc:
            box.append(exc)
            raise

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    with pytest.raises(RuntimeError):
        raise box[0]

    errors = [event for event in captured if event.get("exception")]
    assert len(errors) == 1
    assert errors[0]["mechanism"] == {"type": "threading", "handled": False}
