import pytest

pytest.importorskip("google.cloud.pubsub_v1")
pytest.importorskip("azure.servicebus")

from azure.servicebus import ServiceBusSender
from google.cloud.pubsub_v1 import PublisherClient

from strelton.integrations.messaging_auto import install_messaging_instrumentation


def test_google_pubsub_and_azure_servicebus_classes_are_patchable():
    install_messaging_instrumentation(handler=lambda event: None)
    assert getattr(PublisherClient.publish, "__strelton_messaging__", False)
    assert getattr(ServiceBusSender.send_messages, "__strelton_messaging__", False)
