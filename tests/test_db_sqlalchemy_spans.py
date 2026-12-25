from __future__ import annotations

import pytest

sqlalchemy = pytest.importorskip("sqlalchemy")
from sqlalchemy import exc as sa_exc  # noqa: E402
from sqlalchemy import text  # noqa: E402


@pytest.fixture()
def engine():
    from strelton.integrations import db

    engine = sqlalchemy.create_engine("sqlite://")
    db.instrument_sqlalchemy(engine)
    with engine.begin() as conn:
        conn.execute(text("create table orders (id int, secret text)"))
    return engine


@pytest.fixture()
def spans():
    from strelton.observability.tracing import configure_tracing

    collected: list[dict] = []
    configure_tracing(True, sink=collected.append)
    yield collected
    configure_tracing(False)


def _db_spans(collected):
    return [span for span in collected if span.get("op") == "db"]


def test_span_names_the_dialect_and_scrubs_literals(engine, spans):
    from strelton.observability.tracing import start_transaction

    spans.clear()
    with (
        start_transaction("GET /orders", op="http.server") as request,
        engine.connect() as conn,
    ):
        conn.execute(text("select * from orders where id = 42 and secret = 'hunter2'"))
    span = _db_spans(spans)[0]
    assert span["name"] == "SELECT sqlite"
    assert "None" not in span["name"]
    assert span["attributes"]["db.system"] == "sqlite"
    assert span["attributes"]["db.statement"] == (
        "select * from orders where id = ? and secret = ?"
    )
    assert span["parent_span_id"] == request.span_id


def test_failed_query_reports_an_error_span(engine, spans):
    from strelton.observability.tracing import start_transaction

    spans.clear()
    with (
        start_transaction("GET /orders", op="http.server") as request,
        engine.connect() as conn,
        pytest.raises(sa_exc.OperationalError),
    ):
        conn.execute(text("select * from missing_table"))
    db_spans = _db_spans(spans)
    assert len(db_spans) == 1
    assert db_spans[0]["status"] == "error"
    assert db_spans[0]["attributes"]["db.error_type"] == "OperationalError"
    assert db_spans[0]["parent_span_id"] == request.span_id


def test_timing_state_lives_on_the_execution_context(engine, spans):
    from strelton.observability.tracing import start_transaction

    seen: list = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        seen.append(context)

    sqlalchemy.event.listen(engine, "before_cursor_execute", capture, insert=True)
    try:
        with start_transaction("GET /orders", op="http.server"), engine.connect() as conn:
            for _ in range(3):
                with pytest.raises(sa_exc.OperationalError):
                    conn.execute(text("select * from missing_table"))
    finally:
        sqlalchemy.event.remove(engine, "before_cursor_execute", capture)
    assert seen
    assert all(getattr(context, "_strelton_started", None) is None for context in seen), (
        "a failed statement must not leave timing state behind"
    )
    shared_dicts = [
        cell.cell_contents
        for listener in engine.dispatch.after_cursor_execute
        for cell in (getattr(listener, "__closure__", None) or ())
        if isinstance(cell.cell_contents, dict)
    ]
    assert shared_dicts == [], "listeners must not share a growing dict"


def test_db_span_name_skips_a_missing_target():
    from strelton.integrations.db import db_span

    span = db_span("sqlite", statement="select 1")
    assert span.operation == "SELECT"
    with span:
        pass
    assert span.span is not None
    assert span.span.name == "SELECT"
