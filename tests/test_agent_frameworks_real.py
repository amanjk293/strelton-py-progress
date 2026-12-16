import asyncio
import os

import pytest

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")


def test_real_pydantic_ai_agent_runs_are_instrumented():
    pytest.importorskip("pydantic_ai")
    from pydantic_ai import Agent
    from pydantic_ai.models.test import TestModel

    from strelton.ai.agent_frameworks import instrument_agent_frameworks
    from strelton.observability.tracing import configure_tracing, set_span_sink

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = instrument_agent_frameworks(handler=events.append)
        agent = Agent(TestModel())
        assert agent.run_sync("hi").output is not None
        assert asyncio.run(agent.run("hi")).output is not None
    finally:
        set_span_sink(None)
    assert "pydantic_ai.Agent.run" in patched
    assert "pydantic_ai.Agent.run_sync" in patched
    assert events[-1]["framework"] == "pydantic_ai"
    assert events[-1]["status"] == "ok"
    assert spans[-1]["op"] == "ai.agent"


def test_real_semantic_kernel_invoke_is_instrumented():
    pytest.importorskip("semantic_kernel")
    from semantic_kernel import Kernel
    from semantic_kernel.functions import KernelFunctionFromMethod, kernel_function

    from strelton.ai.agent_frameworks import instrument_agent_frameworks
    from strelton.observability.tracing import configure_tracing, set_span_sink

    @kernel_function
    def hello() -> str:
        return "hi"

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = instrument_agent_frameworks(handler=events.append)
        kernel = Kernel()
        result = asyncio.run(
            kernel.invoke(KernelFunctionFromMethod(hello, plugin_name="test"))
        )
    finally:
        set_span_sink(None)
    assert result.value == "hi"
    assert "semantic_kernel.Kernel.invoke" in patched
    assert events[-1]["framework"] == "semantic_kernel"
    assert events[-1]["kind"] == "invoke"
    assert events[-1]["status"] == "ok"
    assert spans[-1]["op"] == "ai.agent"


def test_real_autogen_agentchat_assistant_agent_is_patchable():
    pytest.importorskip("autogen_agentchat")
    from autogen_agentchat.agents import AssistantAgent

    from strelton.ai.agent_frameworks import instrument_agent_frameworks

    patched = instrument_agent_frameworks(handler=lambda event: None)
    assert "autogen_agentchat.agents.AssistantAgent.run" in patched
    assert getattr(AssistantAgent.run, "__strelton_agent_framework__", False)


def test_real_agno_agent_is_patchable():
    pytest.importorskip("agno")
    from agno.agent import Agent

    from strelton.ai.agent_frameworks import instrument_agent_frameworks

    patched = instrument_agent_frameworks(handler=lambda event: None)
    assert "agno.agent.Agent.run" in patched
    assert "agno.agent.Agent.arun" in patched
    assert getattr(Agent.run, "__strelton_agent_framework__", False)
    assert getattr(Agent.arun, "__strelton_agent_framework__", False)


def test_real_openai_agents_runner_is_patchable():
    pytest.importorskip("agents")
    from agents import Runner

    from strelton.ai.agent_frameworks import instrument_agent_frameworks

    patched = instrument_agent_frameworks(handler=lambda event: None)
    assert "agents.Runner.run" in patched
    assert "agents.Runner.run_sync" in patched
    assert getattr(Runner.run, "__strelton_agent_framework__", False)
    assert getattr(Runner.run_sync, "__strelton_agent_framework__", False)


def test_real_crewai_crew_is_patchable():
    pytest.importorskip("crewai")
    from crewai import Crew

    from strelton.ai.agent_frameworks import instrument_agent_frameworks

    patched = instrument_agent_frameworks(handler=lambda event: None)
    assert "crewai.Crew.kickoff" in patched
    assert "crewai.Crew.kickoff_async" in patched
    assert "crewai.Crew.kickoff_for_each" in patched
    assert getattr(Crew.kickoff, "__strelton_agent_framework__", False)
