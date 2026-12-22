from __future__ import annotations

import json
import multiprocessing
import os
import tempfile

import pytest

import strelton


def worker_that_raises(value):
    raise RuntimeError(f"pool worker failed on {value}")


def worker_that_returns(value):
    return value * 2


@pytest.fixture
def sink():
    handle, path = tempfile.mkstemp(prefix="strelton-pool-", suffix=".jsonl")
    os.close(handle)

    def append(event):
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, default=str) + "\n")

    strelton.init(
        dsn="https://bra_test_" + "a" * 24 + "@localhost/1",
        dry_run=True,
        handler=append,
        environment="test",
        release="1.0.0",
        tracing=False,
    )
    try:
        yield path
    finally:
        strelton.close(5.0)
        if os.path.exists(path):
            os.unlink(path)


def read_events(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def error_events(path):
    return [event for event in read_events(path) if event.get("event_type") == "exception"]


def test_pool_worker_error_is_captured_when_result_is_ignored(sink):
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(1) as pool:
        pool.apply_async(worker_that_raises, (7,))
        pool.close()
        pool.join()
    errors = error_events(sink)
    assert errors, "a pool worker that raises must produce an error event"
    value = errors[0]["exception"]["values"][0]
    assert value["type"] == "RuntimeError"
    assert "pool worker failed on 7" in value["value"]


def test_pool_worker_error_still_raises_through_map(sink):
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(1) as pool, pytest.raises(RuntimeError):
        pool.map(worker_that_raises, [1])
    assert error_events(sink)


def test_pool_results_and_error_callback_are_unchanged(sink):
    ctx = multiprocessing.get_context("fork")
    seen: list = []
    with ctx.Pool(2) as pool:
        assert pool.map(worker_that_returns, [2, 3]) == [4, 6]
        result = pool.apply_async(worker_that_raises, (5,), error_callback=seen.append)
        with pytest.raises(RuntimeError):
            result.get(10)
    assert len(seen) == 1
    assert isinstance(seen[0], RuntimeError)


def test_pool_without_strelton_init_is_unchanged():
    strelton.close(1.0)
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(1) as pool:
        assert pool.map(worker_that_returns, [4]) == [8]
        result = pool.apply_async(worker_that_raises, (1,))
        with pytest.raises(RuntimeError):
            result.get(10)


def test_pool_worker_error_is_labelled_unhandled(sink):
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(1) as pool:
        pool.apply_async(worker_that_raises, (11,))
        pool.close()
        pool.join()
    events = error_events(sink)
    assert len(events) == 1
    assert events[0]["mechanism"] == {
        "type": "multiprocessing.pool",
        "handled": False,
    }
