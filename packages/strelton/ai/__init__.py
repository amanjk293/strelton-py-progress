from __future__ import annotations

import importlib
from typing import Any

# Every export resolves through __getattr__ so that importing one module of this package
# does not drag in the other twelve: init imports five of them, and the other seven cost
# ~10 ms of interpreter time that a non-AI process never uses.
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
    "instrument_agent_frameworks",
    "ContentPolicy",
    "Price",
    "PriceTable",
    "instrument_ai_call",
    "instrument_ai_client",
    "instrument_ai_modules",
    "DataLoadingMonitor",
    "DataLoadingObservation",
    "data_loading_event",
    "Evaluation",
    "EvaluationHooks",
    "DeviceProvider",
    "GpuHealth",
    "collect_gpu_health",
    "gpu_health_event",
    "StreltonLangChainHandler",
    "instrument_langchain",
    "StreltonLlamaIndexHandler",
    "instrument_llamaindex",
    "MLRuntimeFacts",
    "MLRuntimeMonitor",
    "RuntimeAvailability",
    "detect_ml_runtimes",
    "ModelAttempt",
    "ModelResilience",
    "ModelServing",
    "ModelServingHealth",
    "ServingCall",
    "collect_model_serving_health",
    "detect_model_serving",
    "instrument_model_serving",
    "model_serving_event",
    "PromptSignalCounter",
    "TrainingRunMonitor",
    "TrainingRunSummary",
    "track_training_run",
    "training_run",
    "VectorStoreCall",
    "VectorStoreTelemetry",
    "detect_vector_store",
    "install_vector_store_instrumentation",
    "instrument_vector_call",
    "vector_store_span",
]
