import pytest

pytest.importorskip("google.cloud.pubsub_v1")

from google.auth.credentials import AnonymousCredentials
from google.cloud.pubsub_v1 import PublisherClient
from google.cloud.pubsub_v1.types import BatchSettings

from strelton.integrations.messaging_auto import install_messaging_instrumentation
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_pubsub_publish_is_instrumented():
    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    client = PublisherClient(
        credentials=AnonymousCredentials(),
        batch_settings=BatchSettings(max_messages=1000, max_latency=60.0),
    )
    try:
        patched = install_messaging_instrumentation(handler=events.append)
        assert "google.cloud.pubsub_v1.PublisherClient.publish" in patched
        assert getattr(PublisherClient.publish, "__strelton_messaging__", False)
        future = client.publish(
            "projects/test/topics/events", b"payload", ordering_key=""
        )
        assert future is not None
    finally:
        client.stop()
        set_span_sink(None)
    assert events[-1]["system"] == "google_pubsub"
    assert events[-1]["operation"] == "publish"
    assert events[-1]["destination"] == "projects/test/topics/events"
    assert events[-1]["status"] == "ok"
    assert spans[-1]["op"] == "queue.publish"
