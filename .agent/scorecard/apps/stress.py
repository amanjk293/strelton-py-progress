from __future__ import annotations

import asyncio
import builtins
import logging
import threading

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"

HANDLED: list = []


def raise_chain():
    try:
        {}["inner"]
    except KeyError as exc:
        try:
            raise ValueError("middle") from exc
        except ValueError as middle:
            raise RuntimeError("outer") from middle


def raise_group():
    errors = [ValueError("first"), KeyError("second"), OSError("third")]
    raise builtins.ExceptionGroup("batch failed", errors)


def raise_in_thread():
    def worker():
        try:
            raise RuntimeError("thread failure")
        except RuntimeError as exc:
            HANDLED.append(exc)
            raise

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    if HANDLED:
        raise HANDLED.pop()


def raise_in_asyncio_task():
    async def failing():
        raise TimeoutError("asyncio task failure")

    def callback_that_raises():
        raise TimeoutError("asyncio callback failure")

    async def main():
        asyncio.get_running_loop().call_soon(callback_that_raises)
        await asyncio.sleep(0.05)

    asyncio.run(main())


def raise_deep_recursion():
    def descend(depth):
        if depth <= 0:
            raise RecursionError("deep failure")
        return descend(depth - 1)

    return descend(400)


def raise_huge_message():
    raise RuntimeError("huge " + "x" * 5_000_000)


def raise_with_breadcrumbs():
    logger = logging.getLogger("scorecard.breadcrumbs")
    logger.warning("step one")
    logger.warning("step two")
    logger.warning("step three")
    raise RuntimeError("failed after three steps")


def raise_with_locals():
    allowed_value = "kept-for-debugging"
    forbidden_value = SECRET
    raise RuntimeError("locals probe " + allowed_value + forbidden_value)


def _simple(fn, name):
    return {"call": fn, "expect_type": "RuntimeError", "expect_function": name}


FAILURES = {
    "stress_chain": {
        "call": raise_chain,
        "expect_type": "RuntimeError",
        "expect_function": "raise_chain",
        "expect_values": 3,
    },
    "stress_group": {
        "call": raise_group,
        "expect_type": "ExceptionGroup",
        "expect_function": "raise_group",
        "expect_group_children": 3,
    },
    "stress_thread": {
        "call": raise_in_thread,
        "expect_type": "RuntimeError",
        "expect_function": "worker",
        "expect_in_frames": "thread failure",
    },
    "stress_asyncio": {
        "call": raise_in_asyncio_task,
        "expect_type": "TimeoutError",
        "expect_function": "callback_that_raises",
    },
    "stress_deep": {
        "call": raise_deep_recursion,
        "expect_type": "RecursionError",
        "expect_function": "descend",
        "max_capture_ms": 50,
        "max_deliver_ms": 250,
    },
    "stress_huge_message": {
        "call": raise_huge_message,
        "expect_type": "RuntimeError",
        "expect_function": "raise_huge_message",
        "max_capture_ms": 50,
        "max_deliver_ms": 250,
        "max_event_bytes": 300_000,
    },
    "stress_breadcrumbs": {
        "call": raise_with_breadcrumbs,
        "expect_type": "RuntimeError",
        "expect_function": "raise_with_breadcrumbs",
        "expect_breadcrumbs": 3,
    },
    "stress_locals": {
        "call": raise_with_locals,
        "expect_type": "RuntimeError",
        "expect_function": "raise_with_locals",
        "expect_locals": ["allowed_value"],
        "init": {"capture_locals": True, "allowlist": ["allowed_value"]},
    },
}
