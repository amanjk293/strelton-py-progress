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
