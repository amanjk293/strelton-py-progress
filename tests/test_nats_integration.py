import asyncio
import contextlib

import pytest

pytest.importorskip("nats.aio.client")

from nats.aio.client import Client

from strelton.integrations.messaging_auto import install_messaging_instrumentation
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_nats_publish_and_request_are_instrumented():
    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = install_messaging_instrumentation(handler=events.append)
        assert "nats.aio.client.Client.publish" in patched
        assert "nats.aio.client.Client.request" in patched
        assert getattr(Client.publish, "__strelton_messaging__", False)
        assert getattr(Client.request, "__strelton_messaging__", False)

        client = Client()
        with contextlib.suppress(Exception):
            asyncio.run(client.publish("events", b"payload"))
        with contextlib.suppress(Exception):
            asyncio.run(client.request("events", b"payload", 0.01))
    finally:
        set_span_sink(None)

    assert [event["operation"] for event in events] == ["publish", "request"]
    assert all(event["system"] == "nats" for event in events)
    assert all(event["destination"] == "events" for event in events)
    assert [span["op"] for span in spans] == ["queue.publish", "queue.publish"]
