from __future__ import annotations

import functools
import inspect
import sys
import time
from collections.abc import Mapping
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.integrations.queues import publish_span

_MARKER = "__strelton_messaging__"

_ORIGINAL_ATTR = "__strelton_original__"
_HANDLER_ATTR = "__strelton_handler__"
_ROOTS = frozenset({"nats", "google", "azure", "botocore"})


def _emit(
    handler: Optional[Callable[[dict[str, Any]], Any]],
    system: str,
    operation: str,
    destination: str,
    started: float,
    error: Optional[BaseException] = None,
) -> None:
    if handler is None:
        return
    handler(
        {
            "type": "messaging",
            "system": system,
            "operation": operation,
            "destination": destination,
            "status": "error" if error is not None else "ok",
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "error_type": type(error).__name__ if error is not None else None,
        }
    )


def _patch(
    cls: Any,
    method: str,
    factory: Callable[
        [Callable[..., Any], Optional[Callable[[dict[str, Any]], Any]]],
        Callable[..., Any],
    ],
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> bool:
    original = getattr(cls, method, None)
    if not callable(original):
        return False
    if getattr(original, _MARKER, False):
        existing_handler = getattr(original, "__strelton_handler__", None)
        if handler is None or existing_handler is handler or existing_handler == handler:
            return False
        original = getattr(original, "__strelton_original__", None)
        if not callable(original):
            return False
    wrapper = factory(original, handler)
    setattr(wrapper, _MARKER, True)
    setattr(wrapper, _ORIGINAL_ATTR, original)
    setattr(wrapper, _HANDLER_ATTR, handler)
    try:
        setattr(cls, method, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _nats_call(
    original: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], Any]],
    operation: str,
) -> Callable[..., Any]:
    signature = inspect.signature(original)

    def merged_arguments(
        self: Any, subject: str, payload: Any, args: tuple[Any, ...], kwargs: dict[str, Any]
    ) -> Any:
        bound = signature.bind(self, subject, payload, *args, **kwargs)
        current = bound.arguments.get("headers")
        return bound, current

    if inspect.iscoroutinefunction(original):

        @functools.wraps(original)
        async def async_wrapper(
            self: Any, subject: str, payload: Any = b"", *args: Any, **kwargs: Any
        ) -> Any:
            started = time.perf_counter()
            bound, current = merged_arguments(self, subject, payload, args, kwargs)
            try:
                with publish_span(
                    str(subject), attributes={"messaging.system": "nats"}
                ) as envelope:
                    bound.arguments["headers"] = {
                        **(current if isinstance(current, dict) else {}),
                        **envelope.headers,
                    }
                    result = await original(*bound.args, **bound.kwargs)
            except Exception as exc:
                _emit(handler, "nats", operation, str(subject), started, exc)
                raise
            _emit(handler, "nats", operation, str(subject), started)
            return result

        return async_wrapper

    @functools.wraps(original)
    def wrapper(
        self: Any, subject: str, payload: Any = b"", *args: Any, **kwargs: Any
    ) -> Any:
        started = time.perf_counter()
        bound, current = merged_arguments(self, subject, payload, args, kwargs)
        try:
            with publish_span(
                str(subject), attributes={"messaging.system": "nats"}
            ) as envelope:
                bound.arguments["headers"] = {
                    **(current if isinstance(current, dict) else {}),
                    **envelope.headers,
                }
                result = original(*bound.args, **bound.kwargs)
        except Exception as exc:
            _emit(handler, "nats", operation, str(subject), started, exc)
            raise
        _emit(handler, "nats", operation, str(subject), started)
        return result

    return wrapper


def _google_publish(
    original: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> Callable[..., Any]:
    @functools.wraps(original)
    def wrapper(
        self: Any, topic: str, data: Any = b"", *args: Any, **kwargs: Any
    ) -> Any:
        started = time.perf_counter()
        try:
            with publish_span(
                str(topic),
                attributes={"messaging.system": "google_pubsub"},
            ):
                result = original(self, topic, data, *args, **kwargs)
        except Exception as exc:
            _emit(handler, "google_pubsub", "publish", str(topic), started, exc)
            raise
        _emit(handler, "google_pubsub", "publish", str(topic), started)
        return result

    return wrapper


def _azure_send(
    original: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> Callable[..., Any]:
    @functools.wraps(original)
    def wrapper(self: Any, message: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        destination = str(getattr(self, "entity_name", None) or "servicebus")
        try:
            with publish_span(
                destination,
                attributes={"messaging.system": "azure_servicebus"},
            ) as envelope:
                messages = message if isinstance(message, (list, tuple)) else [message]
                for item in messages:
                    try:
                        current = getattr(item, "application_properties", None)
                        item.application_properties = {
                            **(current if isinstance(current, dict) else {}),
                            **envelope.headers,
                        }
                    except (AttributeError, TypeError):
                        continue
                result = original(self, message, **kwargs)
        except Exception as exc:
            _emit(handler, "azure_servicebus", "send", destination, started, exc)
            raise
        _emit(handler, "azure_servicebus", "send", destination, started)
        return result

    return wrapper


def _sqs_call(
    original: Callable[..., Any],
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> Callable[..., Any]:
    @functools.wraps(original)
    def wrapper(self: Any, operation_name: str, api_params: Any, **kwargs: Any) -> Any:
        meta = getattr(self, "meta", None)
        service = getattr(getattr(meta, "service_model", None), "service_name", "")
        if service != "sqs" or operation_name not in {
            "SendMessage",
            "SendMessageBatch",
            "ReceiveMessage",
        }:
            return original(self, operation_name, api_params, **kwargs)
        params = api_params if isinstance(api_params, dict) else {}
        destination = str(
            params.get("QueueUrl")
            or getattr(self, "_strelton_queue", None)
            or "sqs"
        )
        started = time.perf_counter()
        try:
            with publish_span(
                destination,
                attributes={"messaging.system": "aws_sqs"},
            ) as envelope:
                if operation_name == "SendMessage":
                    attrs = params.setdefault("MessageAttributes", {})
                    for key, value in envelope.headers.items():
                        attrs[f"strelton_{key}"] = {
                            "DataType": "String",
                            "StringValue": value,
                        }
                elif operation_name == "SendMessageBatch":
                    for entry in params.get("Entries", ()):
                        attrs = entry.setdefault("MessageAttributes", {})
                        for key, value in envelope.headers.items():
                            attrs[f"strelton_{key}"] = {
                                "DataType": "String",
                                "StringValue": value,
                            }
                result = original(self, operation_name, api_params, **kwargs)
        except Exception as exc:
            _emit(handler, "aws_sqs", operation_name, destination, started, exc)
            raise
        _emit(handler, "aws_sqs", operation_name, destination, started)
        return result

    return wrapper


def _on_messaging_import(name: str) -> None:
    if name.split(".", 1)[0] in _ROOTS:
        install_messaging_instrumentation()


def install_messaging_instrumentation(
    modules: Optional[Mapping[str, Any]] = None,
    *,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> list[str]:
    register_import_callback(_on_messaging_import)
    patched: list[str] = []

    def module(name: str) -> Any:
        return modules.get(name) if modules is not None else sys.modules.get(name)

    nats = module("nats.aio.client")
    if nats is not None:
        client = getattr(nats, "Client", None)
        if client is not None:
            for method in ("publish", "request"):
                if _patch(
                    client,
                    method,
                    functools.partial(_nats_call, operation=method),
                    handler,
                ):
                    patched.append(f"nats.aio.client.Client.{method}")

    pubsub = module("google.cloud.pubsub_v1")
    if pubsub is not None:
        publisher = getattr(pubsub, "PublisherClient", None)
        if publisher is not None and _patch(
            publisher, "publish", _google_publish, handler
        ):
            patched.append("google.cloud.pubsub_v1.PublisherClient.publish")

    servicebus = module("azure.servicebus")
    if servicebus is not None:
        sender = getattr(servicebus, "ServiceBusSender", None)
        if sender is not None and _patch(
            sender, "send_messages", _azure_send, handler
        ):
            patched.append("azure.servicebus.ServiceBusSender.send_messages")

    botocore = module("botocore.client")
    if botocore is not None:
        base = getattr(botocore, "BaseClient", None)
        if base is not None and _patch(base, "_make_api_call", _sqs_call, handler):
            patched.append("botocore.client.BaseClient._make_api_call")

    return patched


__all__ = ["install_messaging_instrumentation"]
