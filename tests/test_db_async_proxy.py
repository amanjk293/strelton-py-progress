import asyncio
import contextlib
import json

from strelton.integrations.db import instrument_asyncpg
from strelton.observability.tracing import configure_tracing, set_span_sink


class _AsyncConnection:
    async def execute(self, statement, *args, **kwargs):
        return "OK"

    async def executemany(self, statement, args):
        return None

    async def fetch(self, statement, *args, **kwargs):
        return [("row",)]

    async def fetchrow(self, statement, *args, **kwargs):
        return ("row",)

    async def fetchval(self, statement, *args, **kwargs):
        return "value"


def _spans():
    spans: list[dict] = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    return spans


def test_fetch_methods_report_the_sql_verb_and_keep_the_method():
    spans = _spans()
    try:
        proxy = instrument_asyncpg(_AsyncConnection(), target="app")
        asyncio.run(
            _drive(
                proxy.fetchval("SELECT $1::text", "sk-live-abcdef1234567890"),
                proxy.fetchrow("SELECT * FROM users WHERE id = $1", 1),
                proxy.fetch("INSERT INTO users VALUES ($1) RETURNING id", 2),
                proxy.executemany("UPDATE users SET name = $1", [("n",)]),
            )
        )
    finally:
        set_span_sink(None)
    assert [span["attributes"]["db.operation"] for span in spans] == [
        "SELECT",
        "SELECT",
        "INSERT",
        "UPDATE",
    ]
    assert [span["attributes"]["db.method"] for span in spans] == [
        "fetchval",
        "fetchrow",
        "fetch",
        "executemany",
    ]
    assert [span["name"] for span in spans] == [
        "SELECT app",
        "SELECT app",
        "INSERT app",
        "UPDATE app",
    ]
    assert "sk-live" not in json.dumps(spans)


async def _drive(*coroutines):
    for coroutine in coroutines:
        await coroutine


def test_a_failing_fetch_marks_the_span_as_an_error():
    spans = _spans()

    class Broken(_AsyncConnection):
        async def fetchval(self, statement, *args, **kwargs):
            raise ValueError("bad query")

    try:
        with_error = instrument_asyncpg(Broken())
        with contextlib.suppress(ValueError):
            asyncio.run(with_error.fetchval("SELECT broken"))
    finally:
        set_span_sink(None)
    assert [span["status"] for span in spans] == ["error"]
    assert spans[0]["attributes"]["db.statement"] == "SELECT broken"
