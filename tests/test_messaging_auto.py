import asyncio
from types import SimpleNamespace

from strelton.integrations.messaging_auto import install_messaging_instrumentation
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_nats_google_azure_and_sqs_instrumentation():
    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    events = []

    class NatsClient:
        def __init__(self):
            self.headers = None

        async def publish(self, subject, payload=b"", headers=None, **kwargs):
            self.headers = headers

    class Publisher:
        def publish(self, topic, data=b"", **kwargs):
            return "future"

    class Message:
        def __init__(self):
            self.application_properties = {}

    class Sender:
        entity_name = "orders"

        def send_messages(self, message, **kwargs):
            self.message = message

    class ServiceModel:
        service_name = "sqs"

    class Meta:
        service_model = ServiceModel()

    class BaseClient:
        meta = Meta()

        def _make_api_call(self, operation_name, api_params, **kwargs):
            self.call = (operation_name, api_params)
            return {"ok": True}

    modules = {
        "nats.aio.client": SimpleNamespace(Client=NatsClient),
        "google.cloud.pubsub_v1": SimpleNamespace(PublisherClient=Publisher),
        "azure.servicebus": SimpleNamespace(ServiceBusSender=Sender),
        "botocore.client": SimpleNamespace(BaseClient=BaseClient),
    }
    patched = install_messaging_instrumentation(modules, handler=events.append)
    assert "nats.aio.client.Client.publish" in patched
    assert "google.cloud.pubsub_v1.PublisherClient.publish" in patched
    assert "azure.servicebus.ServiceBusSender.send_messages" in patched
    assert "botocore.client.BaseClient._make_api_call" in patched

    nats = NatsClient()
    asyncio.run(nats.publish("events", b"payload"))
    assert "traceparent" in nats.headers

    Publisher().publish("topic", b"payload")
    message = Message()
    Sender().send_messages(message)
    assert "traceparent" in message.application_properties

    client = BaseClient()
    client._make_api_call("SendMessage", {"QueueUrl": "orders"})
    assert "strelton_traceparent" in client.call[1]["MessageAttributes"]

    assert [event["system"] for event in events] == [
        "nats",
        "google_pubsub",
        "azure_servicebus",
        "aws_sqs",
    ]
    assert install_messaging_instrumentation(modules, handler=events.append) == []
    set_span_sink(None)


def test_late_messaging_handler_joins_and_cannot_break_publish():
    configure_tracing(True, 1.0)
    set_span_sink(lambda event: None)
    first, late = [], []

    class Publisher:
        def publish(self, topic, data=b"", **kwargs):
            return "future"

    def exploding(event):
        raise RuntimeError("subscriber exploded")

    modules = {"google.cloud.pubsub_v1": SimpleNamespace(PublisherClient=Publisher)}
    try:
        assert install_messaging_instrumentation(modules, handler=first.append) != []
        assert install_messaging_instrumentation(modules, handler=late.append) == []
        assert install_messaging_instrumentation(modules, handler=exploding) == []
        assert Publisher().publish("topic", b"payload") == "future"
    finally:
        set_span_sink(None)
    assert [event["system"] for event in first] == ["google_pubsub"]
    assert [event["system"] for event in late] == ["google_pubsub"]


def test_user_handler_survives_reinit_without_duplicating():
    import strelton

    class Publisher:
        def publish(self, topic, data=b"", **kwargs):
            return "future"

    events: list[dict] = []
    dsn = "https://bra_test_" + "b" * 24 + "@localhost/1"
    install_messaging_instrumentation(
        {"google.cloud.pubsub_v1": SimpleNamespace(PublisherClient=Publisher)},
        handler=events.append,
    )
    for _ in range(3):
        strelton.init(dsn=dsn, dry_run=True, handler=lambda event: None)
        try:
            assert Publisher().publish("topic", b"payload") == "future"
        finally:
            strelton.close(0.5)
    assert len(events) == 3
