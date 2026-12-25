"""A process that speaks no lifespan must not report one as an error.

Django's ASGI handler raises `ValueError("Django can only handle ASGI/HTTP connections, not
lifespan.")` for the lifespan scope and uvicorn carries on without it. Reporting that as an error
meant every Django ASGI deployment with the middleware raised a phantom event at startup.
"""

from __future__ import annotations

import asyncio
from typing import Any

from strelton.integrations.web import ASGIMiddleware


def _drive(app: Any, events: list[dict]) -> None:
    async def run() -> None:
        sent = False

        async def receive() -> dict:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "lifespan.startup"}
            await asyncio.sleep(0.01)
            return {"type": "lifespan.shutdown"}

        async def send(message: dict) -> None:
            return None

        scope = {"type": "lifespan", "asgi": {"version": "3.0"}}
        try:
            await ASGIMiddleware(app, handler=events.append)(scope, receive, send)
        except BaseException:
            return None
        return None

    asyncio.run(run())


def test_app_that_refuses_lifespan_reports_no_error():
    events: list[dict] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        raise ValueError("Django can only handle ASGI/HTTP connections, not lifespan.")

    _drive(app, events)
    assert [event["type"] for event in events] == ["lifespan"]
    assert events[0]["status"] == 0
    assert "exception" not in events[0]


def test_app_that_answers_lifespan_and_fails_is_reported():
    events: list[dict] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        await receive()
        await send({"type": "lifespan.startup.failed", "message": "db down"})
        raise RuntimeError("db down")

    _drive(app, events)
    lifespan = next(event for event in events if event["type"] == "lifespan")
    assert lifespan["status"] == 500
    assert lifespan["exception"]["type"] == "RuntimeError"


def test_clean_lifespan_reports_no_error():
    events: list[dict] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        await receive()
        await send({"type": "lifespan.startup.complete"})

    _drive(app, events)
    assert [event["type"] for event in events] == ["lifespan"]
    assert events[0]["status"] == 200
    assert "exception" not in events[0]
