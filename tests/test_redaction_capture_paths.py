"""End-to-end redaction: what the delivery handler sees, not just `redact()` on a bare string."""

from __future__ import annotations

import json
import logging

import pytest

import strelton

VALUE = "zzz-plain-value-9931"
ENDPOINT = "http://bra_test_" + "a" * 24 + "@127.0.0.1:9/api/1/envelope/"


@pytest.fixture()
def captured():
    events: list[dict] = []
    strelton.init(
        dsn=ENDPOINT,
        mode="inline",
        handler=events.append,
        send_default_pii=False,
        tracing=True,
        traces_sample_rate=1.0,
    )
    try:
        yield events
    finally:
        strelton.close(2.0)


def _wire(events: list[dict]) -> str:
    return json.dumps(events, default=str)


def test_sql_message_container_is_masked(captured):
    strelton.capture_message(
        f"INSERT INTO users (email, password_hash) VALUES ('ann@b.co', '{VALUE}')"
    )
    wire = _wire(captured)
    assert VALUE not in wire
    assert "INSERT INTO users" in wire


def test_sql_params_extra_is_masked(captured):
    strelton.capture_message(
        "query failed",
        sql="SELECT * FROM t WHERE token = $1",
        params=[VALUE],
        query={"sql": "SELECT * FROM t WHERE token = $1", "params": [VALUE]},
    )
    assert VALUE not in _wire(captured)


def test_connection_string_in_exception_is_masked(captured):
    try:
        raise RuntimeError(f"could not connect: postgres://app:{VALUE}@db:5432/orders")
    except RuntimeError as exc:
        strelton.capture_exception(exc)
    wire = _wire(captured)
    assert VALUE not in wire
    assert "postgres://app:" in wire


def test_logging_bridge_repr_dict_is_masked(captured):
    logger = logging.getLogger("redaction-capture-path")
    logger.error("payload %r", {"password": VALUE, "user": "ann"})
    strelton.capture_message("after the log line")
    wire = _wire(captured)
    assert VALUE not in wire
    assert "ann" in wire


def test_unlabelled_params_stay_readable(captured):
    strelton.capture_message(
        "order created",
        query={"sql": "SELECT id FROM orders WHERE kind = 'signup'", "params": ["signup"]},
    )
    wire = _wire(captured)
    assert "params" in wire and "signup" in wire


def test_request_url_query_in_extra_is_masked(captured):
    strelton.capture_message(
        "call failed", request={"url": f"https://api.example/orders?token={VALUE}"}
    )
    assert VALUE not in _wire(captured)


def test_span_attribute_url_query_is_masked(captured):
    with strelton.start_span("http.client") as span:
        span.set_attribute("http.url", f"https://maps.example/geocode?key={VALUE}")
        span.set_attribute("db.statement", f"SELECT * FROM t WHERE token = '{VALUE}'")
    wire = _wire(captured)
    assert wire != "[]"
    assert VALUE not in wire
    assert "maps.example/geocode" in wire


def test_pair_list_extra_is_masked(captured):
    strelton.capture_message(
        "headers", headers=[("password", VALUE), ("Accept", "application/json")]
    )
    wire = _wire(captured)
    assert VALUE not in wire
    assert "application/json" in wire


def test_tuple_pair_authorization_is_masked(captured):
    strelton.capture_message("headers", headers=(("Authorization", VALUE),))
    wire = _wire(captured)
    assert VALUE not in wire
    assert "Authorization" in wire


def test_pair_list_in_breadcrumb_data_is_masked(captured):
    strelton.add_breadcrumb(
        message="request", category="http", data={"headers": [["Cookie", VALUE]]}
    )
    strelton.capture_message("after")
    assert VALUE not in _wire(captured)


def test_pair_shaped_secret_is_scrubbed_from_the_message(captured):
    strelton.capture_message(f"sent {VALUE}", headers=[("password", VALUE)])
    wire = _wire(captured)
    assert VALUE not in wire
    assert "sent " in wire


def test_non_sensitive_pairs_stay_readable(captured):
    strelton.capture_message("headers", headers=[("X-Trace", "abc-123"), ("Accept", "*/*")])
    wire = _wire(captured)
    assert "abc-123" in wire
    assert "*/*" in wire


def test_documented_string_limits_hold_on_the_wire(captured):
    strelton.capture_message("m" * 5000, blob="z" * 6000)
    event = captured[-1]
    assert event["message"] == "m" * 1024 + "...[truncated]"
    assert event["blob"] == "z" * 4096 + "...[truncated]"


def test_documented_ip_truncation_holds_on_the_wire(captured):
    strelton.capture_message("client 203.0.113.77 and 2001:db8:1:2:3:4:5:6 connected")
    assert captured[-1]["message"] == "client 203.0.113.0 and 2001:db8:1:2:: connected"
