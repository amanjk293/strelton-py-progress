from __future__ import annotations

import asyncio
import http.client
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import strelton
from strelton.observability import tracing


def _init(events: list[dict[str, Any]], *, sample_rate: float = 1.0) -> None:
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=sample_rate,
        default_integrations=False,
    )


def test_w3c_headers_round_trip_to_child_transaction() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    try:
        with strelton.start_transaction("GET /checkout", op="http.server") as root:
            headers = tracing.propagation_headers(root)
            context = tracing.continue_trace(headers)
            assert context is not None
            assert context.trace_id == root.trace_id
            assert context.parent_span_id == root.span_id
            with strelton.start_transaction(
                "downstream",
                op="http.client",
                trace_context=context,
            ) as child:
                assert child.trace_id == root.trace_id
                assert child.parent_span_id == root.span_id
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)

    by_name = {event["name"]: event for event in events if event.get("event_type") == "span"}
    assert by_name["downstream"]["trace_id"] == by_name["GET /checkout"]["trace_id"]
    assert by_name["downstream"]["parent_span_id"] == by_name["GET /checkout"]["span_id"]


def test_trace_context_propagates_across_async_tasks() -> None:
    events: list[dict[str, Any]] = []
    _init(events)

    async def workload() -> None:
        with strelton.start_transaction("async-root", op="test") as root:

            async def child_task(index: int) -> None:
                with strelton.start_span(f"async-child-{index}", op="test") as child:
                    assert child.trace_id == root.trace_id
                    await asyncio.sleep(0)

            await asyncio.gather(*(child_task(index) for index in range(3)))

    try:
        asyncio.run(workload())
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)

    spans = [event for event in events if event.get("event_type") == "span"]
    root = next(event for event in spans if event["name"] == "async-root")
    children = [event for event in spans if event["name"].startswith("async-child-")]
    assert len(children) == 3
    for child in children:
        assert child["trace_id"] == root["trace_id"]
        assert child["parent_span_id"] == root["span_id"]


def test_captured_context_can_be_used_from_another_thread() -> None:
    events: list[dict[str, Any]] = []
    _init(events)

    with strelton.start_transaction("thread-root", op="test") as root:
        captured = strelton.capture_trace_context()
        assert captured is not None
        assert captured.trace_id == root.trace_id
        assert captured.parent_span_id == root.span_id
        result: list[tuple[str, str]] = []

        def worker() -> None:
            with strelton.start_transaction(
                "thread-child",
                op="test",
                trace_context=captured,
            ) as child:
                result.append((child.trace_id, child.parent_span_id))

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(timeout=5.0)
        assert not thread.is_alive()

    assert strelton.flush(5.0) is True
    strelton.close(5.0)

    assert result == [(root.trace_id, root.span_id)]
    child = next(
        event
        for event in events
        if event.get("event_type") == "span" and event["name"] == "thread-child"
    )
    assert child["trace_id"] == root.trace_id
    assert child["parent_span_id"] == root.span_id


class _TraceFlags(int):
    @property
    def sampled(self) -> bool:
        return bool(int(self) & 1)


class _OtelSpanContext:
    def __init__(self, trace_id: int, span_id: int, sampled: bool = True) -> None:
        self.trace_id = trace_id
        self.span_id = span_id
        self.trace_flags = _TraceFlags(1 if sampled else 0)
        self.trace_state = "vendor=value"
        self.is_valid = True


def test_opentelemetry_span_context_conversion() -> None:
    trace_id = 0x4BF92F3577B34DA6A3CE929D0E0E4736
    span_id = 0x00F067AA0BA902B7
    context = strelton.trace_context_from_otel(_OtelSpanContext(trace_id, span_id))
    assert context is not None
    assert context.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert context.parent_span_id == "00f067aa0ba902b7"
    assert context.sampled is True
    assert context.tracestate == "vendor=value"

    unsampled = strelton.trace_context_from_otel(_OtelSpanContext(trace_id, span_id, sampled=False))
    assert unsampled is not None
    assert unsampled.sampled is False


def test_invalid_incoming_traceparent_is_ignored() -> None:
    assert tracing.continue_trace({"traceparent": "00-invalid-invalid-01"}) is None
    assert (
        tracing.continue_trace({"traceparent": "ff-" + "1" * 32 + "-" + "2" * 16 + "-01"}) is None
    )
    assert (
        tracing.continue_trace({"traceparent": "00-" + "0" * 32 + "-" + "2" * 16 + "-01"}) is None
    )


def test_zero_sample_rate_drops_spans() -> None:
    events: list[dict[str, Any]] = []
    _init(events, sample_rate=0.0)
    try:
        with strelton.start_transaction("unsampled", op="test") as span:
            assert span.sampled is False
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)
    assert events == []


def test_trace_context_headers_round_trip_with_tracestate_and_baggage() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    try:
        with strelton.start_transaction("root", op="test") as root:
            root.tracestate = "vendor=value"
            root.baggage = {"tenant": "acme", "user": "42"}
            context = strelton.capture_trace_context()
            assert context is not None
            headers = context.to_headers()
            parsed = strelton.continue_trace(headers)
            assert parsed is not None
            assert parsed.trace_id == root.trace_id
            assert parsed.parent_span_id == root.span_id
            assert parsed.sampled is True
            assert parsed.tracestate == "vendor=value"
            assert parsed.baggage == {"tenant": "acme", "user": "42"}
    finally:
        strelton.close(5.0)


def test_remote_trace_context_can_parent_a_span() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    remote = strelton.TraceContext(
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        parent_span_id="00f067aa0ba902b7",
        sampled=False,
        tracestate="vendor=value",
        baggage={"tenant": "acme"},
    )
    try:
        with strelton.start_span("remote-child", op="test", trace_context=remote) as child:
            assert child.trace_id == remote.trace_id
            assert child.parent_span_id == remote.parent_span_id
            assert child.sampled is False
            assert child.tracestate == remote.tracestate
            assert child.baggage == remote.baggage
    finally:
        strelton.close(5.0)


def test_trace_context_can_become_a_span_link() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    remote = strelton.TraceContext(
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        parent_span_id="00f067aa0ba902b7",
    )
    try:
        with strelton.start_span(
            "linked",
            op="test",
            links=[remote.as_link({"link.type": "retry"})],
        ):
            pass
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)
    span = next(event for event in events if event.get("event_type") == "span")
    assert span["links"] == [
        {
            "trace_id": remote.trace_id,
            "span_id": remote.parent_span_id,
            "attributes": {"link.type": "retry"},
        }
    ]


def test_span_links_are_validated_and_capped() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    links: list[dict[str, Any]] = [{"trace_id": "not-a-trace", "span_id": "00f067aa0ba902b7"}]
    links.extend(
        {
            "trace_id": f"{index:032x}",
            "span_id": f"{index + 1:016x}",
        }
        for index in range(1, 34)
    )
    try:
        with strelton.start_span("many-links", op="test", links=links) as span:
            assert len(span.links) == 32
            assert span.truncated is True
            assert all(link["trace_id"] != "not-a-trace" for link in span.links)
    finally:
        strelton.close(5.0)


def test_opentelemetry_mapping_context_is_accepted() -> None:
    context = strelton.trace_context_from_otel(
        {
            "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
            "span_id": "00f067aa0ba902b7",
            "trace_flags": 0,
            "trace_state": "vendor=value",
        }
    )
    assert context is not None
    assert context.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert context.parent_span_id == "00f067aa0ba902b7"
    assert context.sampled is False
    assert context.tracestate == "vendor=value"
    assert strelton.trace_context_from_otel({"trace_id": 0, "span_id": 0}) is None


def test_w3c_traceparent_requires_32_character_trace_id() -> None:
    traceparent = "00-" + "1" * 16 + "-" + "2" * 16 + "-01"
    assert tracing.continue_trace({"traceparent": traceparent}) is None


def test_baggage_properties_are_ignored() -> None:
    traceparent = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    context = tracing.continue_trace(
        {
            "traceparent": traceparent,
            "baggage": "tenant=acme;property=1,user=42",
        }
    )
    assert context is not None
    assert context.baggage == {"tenant": "acme", "user": "42"}


def test_http_instrumentation_injects_w3c_headers_for_cross_service_use() -> None:
    captured: list[dict[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            captured.append({key.lower(): value for key, value in self.headers.items()})
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args: Any) -> None:
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    events: list[dict[str, Any]] = []
    _init(events)
    strelton.instrument_http()
    try:
        with strelton.start_transaction("client-root", op="http.client") as root:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            connection.request("GET", "/")
            response = connection.getresponse()
            response.read()
            connection.close()
            assert response.status == 204
        assert captured
        context = strelton.continue_trace(captured[0])
        assert context is not None
        assert context.trace_id == root.trace_id
        with strelton.start_span("server-child", op="http.server", trace_context=context) as child:
            assert child.trace_id == root.trace_id
            assert child.parent_span_id == context.parent_span_id
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5.0)


def test_trace_context_normalizes_16_character_ids_and_sanitizes_tracestate() -> None:
    context = strelton.TraceContext(
        trace_id="1" * 16,
        parent_span_id="2" * 16,
        tracestate="vendor=value\r\ninjected=1" + "x" * 600,
    )
    headers = context.to_headers()
    assert headers["traceparent"] == f"00-{'0' * 16}{'1' * 16}-{'2' * 16}-01"
    assert "\r" not in headers["tracestate"]
    assert "\n" not in headers["tracestate"]
    assert len(headers["tracestate"]) == 512
    assert context.as_link()["trace_id"] == f"{'0' * 16}{'1' * 16}"


def test_invalid_trace_context_does_not_emit_headers_or_links() -> None:
    context = strelton.TraceContext(trace_id="not-a-trace", parent_span_id="not-a-span")
    assert context.to_headers() == {}
    assert context.as_link() == {}


def test_b3_and_span_links_reject_zero_and_non_hex_ids() -> None:
    assert tracing.continue_trace({"b3": f"{'0' * 32}-{'0' * 16}-1"}) is None
    events: list[dict[str, Any]] = []
    _init(events)
    try:
        with strelton.start_span(
            "invalid-link",
            op="test",
            links=[{"trace_id": "z" * 32, "span_id": "1" * 16}],
        ) as span:
            assert span.links == []
    finally:
        strelton.close(5.0)


def test_remote_16_character_context_is_normalized_when_parenting() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    remote = strelton.TraceContext(trace_id="1" * 16, parent_span_id="2" * 16)
    try:
        with strelton.start_span("normalized-child", op="test", trace_context=remote) as child:
            assert child.trace_id == f"{'0' * 16}{'1' * 16}"
            assert child.parent_span_id == "2" * 16
            headers = tracing.propagation_headers(child)
            assert headers["traceparent"] == f"00-{child.trace_id}-{child.span_id}-01"
    finally:
        strelton.close(5.0)


def test_opentelemetry_span_context_object_is_accepted() -> None:
    class SpanContext:
        is_valid = True
        trace_id = 0x4BF92F3577B34DA6A3CE929D0E0E4736
        span_id = 0x00F067AA0BA902B7
        trace_flags = 1
        trace_state = "vendor=value"

    context = strelton.trace_context_from_otel(SpanContext())
    assert context is not None
    assert context.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert context.parent_span_id == "00f067aa0ba902b7"
    assert context.sampled is True
    assert context.tracestate == "vendor=value"

    SpanContext.is_valid = False
    assert strelton.trace_context_from_otel(SpanContext()) is None


def test_b3_single_and_multi_header_forms_are_accepted() -> None:
    single = tracing.continue_trace({"b3": f"{'1' * 16}-{'2' * 16}-1"})
    assert single is not None
    assert single.trace_id == f"{'0' * 16}{'1' * 16}"
    assert single.parent_span_id == "2" * 16
    assert single.sampled is True

    multi = tracing.continue_trace(
        {
            "x-b3-traceid": "4bf92f3577b34da6a3ce929d0e0e4736",
            "x-b3-spanid": "00f067aa0ba902b7",
            "x-b3-sampled": "0",
        }
    )
    assert multi is not None
    assert multi.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert multi.parent_span_id == "00f067aa0ba902b7"
    assert multi.sampled is False


def test_w3c_future_version_accepts_extra_fields_but_00_does_not() -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    span_id = "00f067aa0ba902b7"

    future = tracing.continue_trace({"traceparent": f"01-{trace_id}-{span_id}-01-vendor-extension"})
    assert future is not None
    assert future.trace_id == trace_id
    assert future.parent_span_id == span_id

    assert (
        tracing.continue_trace({"traceparent": f"00-{trace_id}-{span_id}-01-vendor-extension"})
        is None
    )
    assert tracing.continue_trace({"traceparent": f"ff-{trace_id}-{span_id}-01"}) is None


def test_baggage_propagation_is_bounded() -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    span = tracing.start_transaction(
        "bounded",
        trace_context=tracing.TraceContext(trace_id, "00f067aa0ba902b7", True),
        sampled=True,
    )
    span.baggage = {f"key-{index}": "v" * 300 for index in range(100)}
    try:
        header = tracing.propagation_headers(span)["baggage"]
    finally:
        span.finish()

    assert len(header) <= 8192
    pairs = header.split(",")
    assert len(pairs) <= 32
    for pair in pairs:
        key, _, value = pair.partition("=")
        assert len(key) <= 64
        assert len(value) <= 256


def test_malformed_trace_context_and_headers_do_not_raise() -> None:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    context = tracing.TraceContext(
        trace_id,
        "00f067aa0ba902b7",
        True,
        baggage=[],  # type: ignore[arg-type]
    )
    headers = context.to_headers()
    assert headers["traceparent"] == f"00-{trace_id}-00f067aa0ba902b7-01"
    assert "baggage" not in headers
    assert context.as_link(attributes=[]) == {  # type: ignore[arg-type]
        "trace_id": trace_id,
        "span_id": "00f067aa0ba902b7",
    }
    assert tracing.continue_trace(None) is None

    span = tracing.start_transaction("malformed", trace_context=context, sampled=True)
    try:
        assert span.baggage == {}
    finally:
        span.finish()


def test_malformed_span_inputs_fail_closed() -> None:
    span = tracing.start_span(
        "malformed",
        attributes=[],  # type: ignore[arg-type]
        links=[None, "bad", {}],  # type: ignore[list-item]
        parent_span=object(),
        trace_context=object(),
    )
    try:
        span.set_attributes([])  # type: ignore[arg-type]
        span.add_links(None)  # type: ignore[arg-type]
        span.add_link(
            "4bf92f3577b34da6a3ce929d0e0e4736",
            "00f067aa0ba902b7",
            attributes=[],  # type: ignore[arg-type]
        )
        span.name = "n" * 1000
        span.op = "o" * 500
        span.tracestate = "x" * 1000
        span.baggage = {f"key-{index}": "v" * 300 for index in range(100)}
        span.attributes = {f"key-{index}": index for index in range(100)}
        span.links = [{"trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"}] * 100
        event = span.to_dict()
    finally:
        span.finish()

    assert len(event["name"]) == 512
    assert len(event["op"]) == 128
    assert len(event["tracestate"]) == 512
    assert len(event["baggage"]) == 32
    assert all(len(value) == 256 for value in event["baggage"].values())
    assert len(event["attributes"]) == 64
    assert len(event["links"]) == 32
    assert "attributes" not in event["links"][0]


def test_trace_context_as_link_bounds_attributes() -> None:
    context = tracing.TraceContext(
        "4bf92f3577b34da6a3ce929d0e0e4736",
        "00f067aa0ba902b7",
    )
    link = context.as_link({f"key-{index}": "v" * 300 for index in range(20)})
    assert len(link["attributes"]) == 8


def test_abandoned_span_is_not_retained() -> None:
    import gc

    before = tracing.active_span_count()
    span = tracing.start_span("abandoned", bind=False)
    assert tracing.active_span_count() == before + 1
    del span
    gc.collect()
    assert tracing.active_span_count() == before
