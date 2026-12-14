import pytest

pytest.importorskip("boto3")
pytest.importorskip("botocore.stub")

import boto3
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from strelton.integrations.messaging_auto import install_messaging_instrumentation
from strelton.observability.tracing import configure_tracing, set_span_sink


def _client():
    return boto3.client(
        "sqs",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )


def test_real_sqs_send_message_success_and_error_are_instrumented():
    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = install_messaging_instrumentation(handler=events.append)
        assert "botocore.client.BaseClient._make_api_call" in patched

        client = _client()
        stubber = Stubber(client)
        stubber.add_response(
            "send_message", {"MessageId": "m1", "MD5OfMessageBody": "abc"}
        )
        with stubber:
            result = client.send_message(
                QueueUrl="https://sqs.example/queue", MessageBody="hello"
            )
        assert result["MessageId"] == "m1"

        error_stubber = Stubber(client)
        error_stubber.add_client_error(
            "send_message",
            service_error_code="InvalidParameterValue",
            service_message="bad message",
        )
        with error_stubber, pytest.raises(ClientError):
            client.send_message(
                QueueUrl="https://sqs.example/queue", MessageBody="hello"
            )
    finally:
        set_span_sink(None)

    assert [event["operation"] for event in events] == ["SendMessage", "SendMessage"]
    assert [event["status"] for event in events] == ["ok", "error"]
    assert events[0]["system"] == "aws_sqs"
    assert events[0]["destination"] == "https://sqs.example/queue"
    assert events[1]["error_type"] == "ClientError"
    assert [span["op"] for span in spans] == ["queue.publish", "queue.publish"]
