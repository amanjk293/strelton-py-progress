from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS = {
    "ContentPolicy": ".ai",
    "DataLoadingMonitor": ".data_loading",
    "DataLoadingObservation": ".data_loading",
    "DeviceProvider": ".gpu_health",
    "Evaluation": ".evaluations",
    "EvaluationHooks": ".evaluations",
    "GpuHealth": ".gpu_health",
    "MLRuntimeFacts": ".ml_runtime",
    "MLRuntimeMonitor": ".ml_runtime",
    "ModelAttempt": ".model_resilience",
    "ModelResilience": ".model_resilience",
    "ModelServing": ".model_serving",
    "ModelServingHealth": ".model_serving",
    "Price": ".ai",
    "PriceTable": ".ai",
    "PromptSignalCounter": ".prompt_signals",
    "RuntimeAvailability": ".ml_runtime",
    "ServingCall": ".model_serving",
    "StreltonLangChainHandler": ".langchain",
    "StreltonLlamaIndexHandler": ".llamaindex",
    "TrainingRunMonitor": ".training_runs",
    "TrainingRunSummary": ".training_runs",
    "VectorStoreCall": ".vector_stores",
    "VectorStoreTelemetry": ".vector_stores",
    "collect_gpu_health": ".gpu_health",
    "collect_model_serving_health": ".model_serving",
    "data_loading_event": ".data_loading",
    "detect_ml_runtimes": ".ml_runtime",
    "detect_model_serving": ".model_serving",
    "detect_vector_store": ".vector_stores",
    "gpu_health_event": ".gpu_health",
    "install_vector_store_instrumentation": ".vector_stores",
    "instrument_agent_frameworks": ".agent_frameworks",
    "instrument_ai_call": ".ai",
    "instrument_ai_client": ".ai",
    "instrument_ai_modules": ".ai",
    "instrument_langchain": ".langchain",
    "instrument_llamaindex": ".llamaindex",
    "instrument_model_serving": ".model_serving",
    "instrument_vector_call": ".vector_stores",
    "model_serving_event": ".model_serving",
    "track_training_run": ".training_runs",
    "training_run": ".training_runs",
    "vector_store_span": ".vector_stores",
}

_AI_ROOTS = frozenset(
    {
        "openai",
        "google.generativeai",
        "cohere",
        "groq",
        "litellm",
        "ollama",
        "anthropic",
        "mistral",
        "together",
        "fireworks",
        "vllm",
        "langchain",
        "langchain_core",
        "langgraph",
        "llama_index",
        "crewai",
        "pydantic_ai",
        "autogen",
        "autogen_agentchat",
        "semantic_kernel",
        "agno",
        "agents",
        "qdrant_client",
        "chromadb",
        "pinecone",
        "pymilvus",
        "weaviate",
        "pgvector",
        "qdrant",
        "chroma",
        "faiss",
    }
)

__all__ = list(_EXPORTS)


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
