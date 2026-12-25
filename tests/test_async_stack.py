from __future__ import annotations

import asyncio

from strelton.core.hooks import Hooks


def test_asyncio_handler_records_task_name_and_await_chain() -> None:
    events: list[dict] = []
    hooks = Hooks(events.append)

    async def inner() -> None:
        await asyncio.sleep(0)
        raise RuntimeError("boom")

    async def outer() -> None:
        await inner()

    async def run() -> None:
        task = asyncio.create_task(outer(), name="worker")
        try:
            await task
        except RuntimeError as exc:
            hooks._asyncio_handler(
                asyncio.get_running_loop(),
                {"exception": exc, "task": task, "message": "task failed"},
            )

    asyncio.run(run())
    event = events[0]
    assert event["task"] == "worker"
    assert event["mechanism"] == {"type": "asyncio", "handled": False}
    functions = [frame["function"] for frame in event["await_chain"]]
    assert functions[0] == "outer"
    assert "inner" in functions


def test_asyncio_handler_marks_cancelled_tasks() -> None:
    events: list[dict] = []
    hooks = Hooks(events.append)

    async def sleeper() -> None:
        await asyncio.sleep(60)

    async def run() -> None:
        task = asyncio.create_task(sleeper(), name="cancelled-worker")
        await asyncio.sleep(0)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError as exc:
            hooks._asyncio_handler(
                asyncio.get_running_loop(),
                {"exception": exc, "task": task, "message": "cancelled"},
            )

    asyncio.run(run())
    assert events[0]["cancelled"] is True
    assert events[0]["task"] == "cancelled-worker"


def test_loop_created_after_install_reports_an_unretrieved_task_error() -> None:
    import gc

    events: list[dict] = []
    hooks = Hooks(events.append)
    hooks.install()
    loop = asyncio.new_event_loop()
    try:

        async def boom() -> None:
            raise ValueError("nobody awaited me")

        task = loop.create_task(boom(), name="late-loop-worker")
        loop.run_until_complete(asyncio.sleep(0.01))
        assert task.done()
        del task
        gc.collect()
        loop.run_until_complete(asyncio.sleep(0))
    finally:
        loop.close()
        hooks.uninstall()
    assert len(events) == 1
    event = events[0]
    assert event["mechanism"] == {"type": "asyncio", "handled": False}
    assert event["task"] == "late-loop-worker"
    assert event["type"] == "ValueError"
    assert event["message"] == "Task exception was never retrieved"


def test_uninstall_puts_the_event_loop_factory_back() -> None:
    from asyncio import events as asyncio_events

    original = asyncio_events.new_event_loop
    hooks = Hooks(lambda event: None)
    hooks.install()
    assert asyncio_events.new_event_loop is not original
    hooks.uninstall()
    assert asyncio_events.new_event_loop is original
