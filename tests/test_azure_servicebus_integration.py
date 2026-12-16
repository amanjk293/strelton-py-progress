import pytest

pytest.importorskip("azure.servicebus")

from azure.core.credentials import AzureSasCredential
from azure.servicebus import ServiceBusMessage, ServiceBusSender
from azure.servicebus.exceptions import ServiceBusError

from strelton.integrations.messaging_auto import install_messaging_instrumentation
from strelton.observability.tracing import configure_tracing, set_span_sink


def test_real_azure_servicebus_send_error_is_instrumented():
    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    sender = ServiceBusSender(
        "example.servicebus.windows.net",
        AzureSasCredential("SharedAccessSignature sr=x"),
        queue_name="orders",
        retry_total=0,
    )
    try:
        patched = install_messaging_instrumentation(handler=events.append)
        assert "azure.servicebus.ServiceBusSender.send_messages" in patched
        assert getattr(ServiceBusSender.send_messages, "__strelton_messaging__", False)
        with pytest.raises(ServiceBusError):
            sender.send_messages(ServiceBusMessage("hello"), timeout=1)
    finally:
        sender.close()
        set_span_sink(None)
    assert events[-1]["system"] == "azure_servicebus"
    assert events[-1]["operation"] == "send"
    assert events[-1]["destination"] == "orders"
    assert events[-1]["status"] == "error"
    assert spans[-1]["op"] == "queue.publish"
