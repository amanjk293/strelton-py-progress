from __future__ import annotations

import importlib
from typing import Any

_EXPORT_MODULES = {
    "agent_frameworks": (
        "instrument_agent_frameworks",
    ),
    "ai": (
        "ContentPolicy",
        "Price",
        "PriceTable",
        "instrument_ai_call",
        "instrument_ai_client",
        "instrument_ai_modules",
    ),
    "data_loading": (
        "DataLoadingMonitor",
        "DataLoadingObservation",
        "data_loading_event",
    ),
    "evaluations": (
        "Evaluation",
        "EvaluationHooks",
    ),
    "gpu_health": (
        "DeviceProvider",
        "GpuHealth",
        "collect_gpu_health",
        "gpu_health_event",
    ),
    "langchain": (
        "StreltonLangChainHandler",
        "instrument_langchain",
    ),
    "llamaindex": (
        "StreltonLlamaIndexHandler",
        "instrument_llamaindex",
    ),
    "ml_runtime": (
        "MLRuntimeFacts",
        "MLRuntimeMonitor",
        "RuntimeAvailability",
        "detect_ml_runtimes",
    ),
    "model_resilience": (
        "ModelAttempt",
        "ModelResilience",
    ),
    "model_serving": (
        "ModelServing",
        "ModelServingHealth",
        "ServingCall",
        "collect_model_serving_health",
        "detect_model_serving",
        "instrument_model_serving",
        "model_serving_event",
    ),
    "prompt_signals": (
        "PromptSignalCounter",
    ),
    "training_runs": (
        "TrainingRunMonitor",
        "TrainingRunSummary",
        "track_training_run",
        "training_run",
    ),
    "vector_stores": (
        "VectorStoreCall",
        "VectorStoreTelemetry",
        "detect_vector_store",
        "install_vector_store_instrumentation",
        "instrument_vector_call",
        "vector_store_span",
    ),
}

_EXPORTS = {name: module for module, group in _EXPORT_MODULES.items() for name in group}


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f".{module}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)

__all__ = [
    "ContentPolicy",
    "DataLoadingMonitor",
    "DataLoadingObservation",
    "DeviceProvider",
    "Evaluation",
    "EvaluationHooks",
    "GpuHealth",
    "MLRuntimeFacts",
    "MLRuntimeMonitor",
    "ModelAttempt",
    "ModelResilience",
    "ModelServing",
    "ModelServingHealth",
    "Price",
    "PriceTable",
    "PromptSignalCounter",
    "RuntimeAvailability",
    "ServingCall",
    "StreltonLangChainHandler",
    "StreltonLlamaIndexHandler",
    "TrainingRunMonitor",
    "TrainingRunSummary",
    "VectorStoreCall",
    "VectorStoreTelemetry",
    "collect_gpu_health",
    "collect_model_serving_health",
    "data_loading_event",
    "detect_ml_runtimes",
    "detect_model_serving",
    "detect_vector_store",
    "gpu_health_event",
    "install_vector_store_instrumentation",
    "instrument_agent_frameworks",
    "instrument_ai_call",
    "instrument_ai_client",
    "instrument_ai_modules",
    "instrument_langchain",
    "instrument_llamaindex",
    "instrument_model_serving",
    "instrument_vector_call",
    "model_serving_event",
    "track_training_run",
    "training_run",
    "vector_store_span",
]
