from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any

from strelton.observability import tracing


class BadStr:
    def __str__(self) -> str:
        raise RuntimeError("no string")


class BadMapping(dict[str, Any]):
    def items(self) -> Any:  # type: ignore[override]
        raise RuntimeError("no items")


class BadBool:
    def __bool__(self) -> bool:
        raise RuntimeError("no bool")


class BadValidity:
    @property
    def is_valid(self) -> bool:
        raise RuntimeError("no validity")


class BadFlags:
    trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    span_id = "00f067aa0ba902b7"
    trace_flags = BadStr()
    trace_state = BadStr()


def _values() -> Iterator[Any]:
    yield from (
        None,
        True,
        False,
        0,
        -1,
        1.5,
        "x",
        b"x",
        BadStr(),
        object(),
        [],
        [1, 2],
        [{"trace_id": BadStr(), "span_id": BadStr(), "attributes": BadMapping()}],
        {},
        {1: 2},
        BadMapping(),
        BadBool(),
        BadValidity(),
        BadFlags(),
    )


def test_tracing_public_inputs_never_raise() -> None:
    randomizer = random.Random(20261222)
    values = list(_values())
    for _ in range(400):
        before = tracing.active_span_count()
        first = randomizer.choice(values)
        second = randomizer.choice(values)
        third = randomizer.choice(values)

        headers = {
            "traceparent": third,
            "tracestate": first,
            "baggage": second,
            "b3": first,
            "x-b3-traceid": second,
            "x-b3-spanid": third,
        }
        context = tracing.continue_trace(headers)
        if context is not None:
            context.to_headers()
            context.as_link({"first": first, "second": second})

        tracing.trace_context_from_otel(first)
        tracing.propagation_headers(first)
        tracing.continue_trace(BadMapping())

        span = tracing.start_span(
            "fuzz",
            attributes=first,
            links=second,
            sampled=third,
            start_timestamp=first,
            bind=False,
            parent_span=second,
            trace_context=third,
        )
        try:
            span.set_attributes(first)
            span.add_links(second)
            span.add_link(first, second, attributes=third)
            span.set_status("ok", first)
            span.remove_attribute(second)
            span.to_dict()
            span.end(first)
        finally:
            span.finish()

        context = tracing.TraceContext(  # type: ignore[arg-type]
            first,
            second,
            True,
            tracestate=third,
            baggage=BadMapping(),
        )
        context.to_headers()
        context.as_link()
        assert tracing.active_span_count() == before
