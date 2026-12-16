from __future__ import annotations

import functools
import inspect
import sys
import time
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Optional, cast

from strelton.core.import_hook import register_import_callback
from strelton.observability.tracing import start_span

_VECTOR_CLASSES = {
    "qdrant_client": (
        (
            "QdrantClient",
            ("search", "query_points", "upsert", "delete", "retrieve", "scroll"),
        ),
        (
            "AsyncQdrantClient",
            ("search", "query_points", "upsert", "delete", "retrieve", "scroll"),
        ),
    ),
    "chromadb": (("Collection", ("query", "get", "add", "update", "upsert", "delete")),),
    "pinecone": (("Index", ("query", "upsert", "delete", "fetch")),),
    "pymilvus": (("Collection", ("search", "query", "insert", "upsert", "delete")),),
    "weaviate.collections.query": (
        (
            "_QueryCollection",
            (
                "near_vector",
                "near_text",
                "near_object",
                "bm25",
                "hybrid",
                "fetch_objects",
                "fetch_object_by_id",
                "fetch_objects_by_ids",
            ),
        ),
        (
            "_QueryCollectionAsync",
            (
                "near_vector",
                "near_text",
                "near_object",
                "bm25",
                "hybrid",
                "fetch_objects",
                "fetch_object_by_id",
                "fetch_objects_by_ids",
            ),
        ),
    ),
    "weaviate.collections.data.sync": (
        (
            "_DataCollection",
            ("insert", "insert_many", "update", "replace", "delete_by_id", "delete_many"),
        ),
    ),
    "weaviate.collections.data.async_": (
        (
            "_DataCollectionAsync",
            ("insert", "insert_many", "update", "replace", "delete_by_id", "delete_many"),
        ),
    ),
    "weaviate.collections.aggregate": (
        ("_AggregateCollection", ("over_all", "near_vector", "near_text", "near_object")),
        (
            "_AggregateCollectionAsync",
            ("over_all", "near_vector", "near_text", "near_object"),
        ),
    ),
}
_STORE_NAMES = {
    "qdrant_client": "qdrant",
    "chromadb": "chroma",
    "pinecone": "pinecone",
    "pymilvus": "milvus",
    "weaviate.collections.query": "weaviate",
    "weaviate.collections.data.sync": "weaviate",
    "weaviate.collections.data.async_": "weaviate",
    "weaviate.collections.aggregate": "weaviate",
}
_MARKERS = {
    "pgvector": ("pgvector",),
    "qdrant": ("qdrant_client", "qdrant"),
    "weaviate": ("weaviate",),
    "pinecone": ("pinecone",),
    "chroma": ("chromadb", "chroma"),
    "faiss": ("faiss",),
}


@dataclass(frozen=True)
class VectorStoreCall:
    store: str
    operation: str
    duration_ms: float
    result_count: int
    status: str
    error_type: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "store": self.store,
            "operation": self.operation,
            "duration_ms": self.duration_ms,
            "result_count": self.result_count,
            "status": self.status,
            "error_type": self.error_type,
        }


class VectorStoreTelemetry:
    def __init__(
        self,
        *,
        max_calls: int = 1000,
        handler: Optional[Callable[[dict[str, Any]], Any]] = None,
    ) -> None:
        if max_calls < 1:
            raise ValueError("max_calls must be positive")
        self.max_calls = int(max_calls)
        self.handler = handler
        self._calls: list[VectorStoreCall] = []

    def record(
        self,
        store: str,
        operation: str,
        *,
        duration_ms: float,
        result_count: int = 0,
        status: str = "ok",
        error_type: str = "",
    ) -> VectorStoreCall:
        if not isinstance(store, str) or not store.strip():
            raise ValueError("store is required")
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("operation is required")
        if status not in {"ok", "error"}:
            raise ValueError("unsupported status")
        if type(result_count) is not int or result_count < 0:
            raise ValueError("result_count must be a non-negative integer")
        if not _finite(duration_ms) or duration_ms < 0:
            raise ValueError("duration_ms must be non-negative")
        entry = VectorStoreCall(
            store=store.strip()[:64],
            operation=operation.strip()[:64],
            duration_ms=round(float(duration_ms), 3),
            result_count=result_count,
            status=status,
            error_type=str(error_type or "")[:64],
        )
        self._calls.append(entry)
        if len(self._calls) > self.max_calls:
            del self._calls[0]
        if self.handler is not None:
            self.handler({"type": "vector_store_call", **entry.as_dict()})
        return entry

    def summary(self) -> dict[str, Any]:
        stores = Counter(entry.store for entry in self._calls)
        operations = Counter(entry.operation for entry in self._calls)
        durations = [entry.duration_ms for entry in self._calls]
        return {
            "calls": len(self._calls),
            "stores": dict(stores),
            "operations": dict(operations),
            "errors": sum(1 for entry in self._calls if entry.status == "error"),
            "result_count": sum(entry.result_count for entry in self._calls),
            "average_duration_ms": round(sum(durations) / len(durations), 3)
            if durations
            else 0.0,
            "max_duration_ms": max(durations) if durations else 0.0,
            "max_calls": self.max_calls,
        }

    def event(self) -> dict[str, Any]:
        event = {"type": "vector_store_summary", **self.summary()}
        if self.handler is not None:
            self.handler(event)
        return event

    def reset(self) -> None:
        self._calls.clear()


class _CallState:
    def __init__(self) -> None:
        self.result_count = 0
        self.status = "ok"
        self.error_type = ""


@contextmanager
def vector_store_span(
    store: str,
    operation: str,
    *,
    telemetry: Optional[VectorStoreTelemetry] = None,
) -> Iterator[_CallState]:
    state = _CallState()
    started = time.perf_counter()
    span = start_span(f"vector {store} {operation}", op="db.vector")
    try:
        with span:
            span.set_attribute("vector.store", store)
            span.set_attribute("vector.operation", operation)
            yield state
            span.set_attribute("vector.result_count", state.result_count)
            if state.status == "error":
                span.set_status("error")
    except Exception as exc:
        state.status = "error"
        state.error_type = type(exc).__name__
        raise
    finally:
        if telemetry is not None:
            telemetry.record(
                store,
                operation,
                duration_ms=(time.perf_counter() - started) * 1000.0,
                result_count=state.result_count,
                status=state.status,
                error_type=state.error_type,
            )


def instrument_vector_call(
    func: Optional[Callable[..., Any]] = None,
    *,
    store: str,
    operation: Optional[str] = None,
    telemetry: Optional[VectorStoreTelemetry] = None,
    result_counter: Optional[Callable[[Any], int]] = None,
) -> Callable[..., Any]:
    if func is None:
        return lambda target: instrument_vector_call(
            target,
            store=store,
            operation=operation,
            telemetry=telemetry,
            result_counter=result_counter,
        )
    name = operation or str(getattr(func, "__name__", "call"))
    if inspect.iscoroutinefunction(func):

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            with vector_store_span(store, name, telemetry=telemetry) as state:
                result = await func(*args, **kwargs)
                state.result_count = _count(result, result_counter)
                return result

        return async_wrapper

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        with vector_store_span(store, name, telemetry=telemetry) as state:
            result = func(*args, **kwargs)
            state.result_count = _count(result, result_counter)
            return result

    return wrapper


def _on_vector_import(name: str) -> None:
    root = name.split(".", 1)[0]
    if root in _VECTOR_CLASSES:
        install_vector_store_instrumentation()


def install_vector_store_instrumentation(
    modules: Optional[Mapping[str, Any]] = None,
    *,
    telemetry: Optional[VectorStoreTelemetry] = None,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> list[str]:
    register_import_callback(_on_vector_import)
    active = telemetry if telemetry is not None else VectorStoreTelemetry(handler=handler)
    patched: list[str] = []
    for module_name, classes in _VECTOR_CLASSES.items():
        module = (
            modules.get(module_name)
            if modules is not None
            else sys.modules.get(module_name)
        )
        if module is None:
            continue
        store = _STORE_NAMES.get(module_name, module_name)
        for class_name, methods in classes:
            cls = getattr(module, class_name, None)
            if cls is None:
                continue
            for method in methods:
                original = getattr(cls, method, None)
                if not callable(original) or getattr(original, "__strelton_vector__", False):
                    continue
                wrapper = instrument_vector_call(
                    original,
                    store=store,
                    operation=method,
                    telemetry=active,
                )
                cast(Any, wrapper).__strelton_vector__ = True
                try:
                    setattr(cls, method, wrapper)
                except (AttributeError, TypeError):
                    continue
                patched.append(f"{module_name}.{class_name}.{method}")
    return patched


def detect_vector_store(module_name: Any) -> Optional[str]:
    if not isinstance(module_name, str):
        return None
    name = module_name.strip().lower()
    for store, markers in _MARKERS.items():
        if any(name == marker or name.startswith(marker + ".") for marker in markers):
            return store
    return None


def _count(result: Any, counter: Optional[Callable[[Any], int]]) -> int:
    if counter is not None:
        try:
            counter_value = counter(result)
        except Exception:
            return 0
        return max(0, int(counter_value)) if isinstance(counter_value, int) else 0
    if isinstance(result, (list, tuple, set)):
        return len(result)
    if isinstance(result, dict):
        for key in ("ids", "documents", "metadatas", "data", "matches", "points"):
            item = result.get(key)
            if isinstance(item, (list, tuple, set)):
                return len(item)
        return len(result)
    objects = getattr(result, "objects", None)
    if isinstance(objects, (list, tuple, set)):
        return len(objects)
    return 0


def _finite(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    try:
        return float(value) == float(value) and abs(float(value)) != float("inf")
    except (TypeError, ValueError, OverflowError):
        return False


__all__ = [
    "VectorStoreCall",
    "VectorStoreTelemetry",
    "detect_vector_store",
    "install_vector_store_instrumentation",
    "instrument_vector_call",
    "vector_store_span",
]
