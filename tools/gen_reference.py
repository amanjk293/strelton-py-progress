from __future__ import annotations

import argparse
import ast
import dataclasses
import inspect
import json
from pathlib import Path
from typing import Any

import strelton
from strelton._facade import _INIT_OPTION_ENV, _KNOWN_INIT_OPTIONS
from strelton.core.config import Config

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs" / "reference"

FIELD_ENV = {
    "queue_dir": "`STRELTON_QUEUE_DIR` or `STRELTON_SPOOL`",
    "connection": "`STRELTON_DSN` or `STRELTON_KEY`",
    "tracing_enabled": "`STRELTON_TRACING` or `STRELTON_TRACING_ENABLED`",
    "environment_source": "derived",
    "release_source": "derived",
}

FIELD_ENV_VAR = {
    "queue_dir": "STRELTON_QUEUE_DIR",
    "connection": "STRELTON_DSN",
    "tracing_enabled": "STRELTON_TRACING",
}

FIELD_MEANING = {
    "enabled": "Enable or disable the SDK",
    "debug": "Emit SDK debug logs",
    "dry_run": "Inspect without network delivery",
    "sample_rate": "Error and message sample rate",
    "environment": "Deployment environment",
    "release": "Release identifier",
    "environment_source": "Detected source of the environment",
    "release_source": "Detected source of the release",
    "region": "Data region",
    "service": "Service name",
    "log_level": "SDK log level",
    "process_model": (
        "Delivery process model: `auto`, `thread`, `inline` or `at_exit` "
        "(`atexit` is an alias)"
    ),
    "queue_dir": "Disk queue directory",
    "spool_per_pid": "Give each process its own subdirectory under `queue_dir`",
    "importtime_path": "Import-time report path",
    "host_agent_socket": "Host agent socket path",
    "tunnel": "Relay tunnel identifier",
    "profiling": "Enable profiling",
    "perf": "Performance mode",
    "init": "Initialisation mode",
    "tracing_enabled": "Enable tracing",
    "traces_sample_rate": "Trace sample rate",
    "redaction_enabled": "Enable built-in recursive redaction",
    "redaction_keys_add": "Additional redaction keys",
    "redaction_patterns_add": "Additional redaction patterns",
    "redaction_entropy": "Enable entropy redaction",
    "redaction_ip": "IP address policy",
    "consent_default": "Default consent categories",
    "ignore_errors": "Error types to ignore",
    "control_flow": "Control-flow exception policy",
    "dedupe_window": (
        "Suppression window in seconds; `0.0` sends every capture, like the other SDKs "
        "measured in `docs/benchmarks/dedupe-defaults.json`"
    ),
    "dedupe_max_entries": "Maximum deduplication entries",
    "breadcrumbs_logging": "Capture logging breadcrumbs",
    "breadcrumbs_http": "Capture HTTP breadcrumbs",
    "breadcrumbs_db": "Capture database breadcrumbs",
    "max_breadcrumbs": "Maximum stored breadcrumbs",
    "connection": "Parsed DSN connection",
}


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _type_name(value: Any) -> str:
    if isinstance(value, type):
        return value.__name__
    return (
        str(value)
        .replace("typing.", "")
        .replace("strelton.core.connection.", "")
        .replace("strelton.", "")
    )


def _field_env_var(name: str) -> str:
    return FIELD_ENV_VAR.get(name, f"STRELTON_{name.upper()}")


def field_keyword(name: str) -> str | None:
    variable = _field_env_var(name)
    for option, env_var in _INIT_OPTION_ENV.items():
        if env_var == variable:
            return option
    return name if name in _KNOWN_INIT_OPTIONS else None


def _config_document() -> str:
    lines = [
        "# Configuration reference",
        "",
        "Generated from `strelton.Config` by `tools/gen_reference.py`.",
        "",
        "The Keyword column is what to pass to `strelton.init()`: the field name is "
        "not always the keyword (`process_model` is `mode`, `tracing_enabled` is "
        "`tracing`), and a field marked environment only is read from its variable, "
        "never from a keyword.",
        "",
        "| Field | Type | Default | Environment | Keyword | Meaning |",
        "|---|---|---|---|---|---|",
    ]
    for field in dataclasses.fields(Config):
        env = FIELD_ENV.get(field.name, f"`{_field_env_var(field.name)}`")
        keyword = field_keyword(field.name)
        keyword_cell = f"`{keyword}`" if keyword else "environment only"
        meaning = FIELD_MEANING.get(field.name, "")
        lines.append(
            f"| `{field.name}` | `{_cell(_type_name(field.type))}` | "
            f"`{_cell(repr(field.default))}` | {env} | {keyword_cell} | {_cell(meaning)} |"
        )
    lines.append("")
    return "\n".join(lines)


def _signature(name: str, value: Any) -> str:
    if name == "__version__":
        return repr(value)
    try:
        text = str(inspect.signature(value))
    except (TypeError, ValueError):
        return ""
    return (
        text.replace("typing.", "")
        .replace("strelton.core.connection.", "")
        .replace("strelton.", "")
    )


def _api_document() -> str:
    lines = [
        "# Public API reference",
        "",
        "Generated from `strelton.__all__` and live signatures by "
        "`tools/gen_reference.py`.",
        "",
        "| Symbol | Kind | Signature | Module |",
        "|---|---|---|---|",
    ]
    for name in strelton.__all__:
        value = getattr(strelton, name)
        kind = "class" if inspect.isclass(value) else "function"
        if name == "__version__":
            kind = "constant"
        signature = _signature(name, value)
        module = getattr(value, "__module__", "strelton")
        lines.append(
            f"| `{name}` | {kind} | `{_cell(signature)}` | `{_cell(module)}` |"
        )
    lines.append("")
    return "\n".join(lines)


def _exports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "__all__"
                    and isinstance(node.value, (ast.List, ast.Tuple))
                ):
                    return [
                        element.value
                        for element in node.value.elts
                        if isinstance(element, ast.Constant)
                        and isinstance(element.value, str)
                    ]
    return []


PROVIDER_MODULES = {
    "Agno": "`strelton.ai.agent_frameworks`",
    "Airflow": "`strelton.integrations.orchestration_auto`",
    "Anthropic": "`strelton.ai.ai`",
    "AutoGen": "`strelton.ai.agent_frameworks`",
    "AWS SQS": "`strelton.integrations.messaging_auto`",
    "Azure Service Bus": "`strelton.integrations.messaging_auto`",
    "Chroma": "`strelton.ai.vector_stores`",
    "Cohere": "`strelton.ai.ai`",
    "CrewAI": "`strelton.ai.agent_frameworks`",
    "Dagster": "`strelton.integrations.orchestration_auto`",
    "Discord": "`strelton.ops.notifications`",
    "GitHub": "`strelton.ops.notifications`",
    "GitLab": "`strelton.ops.notifications`",
    "Google Pub/Sub": "`strelton.integrations.messaging_auto`",
    "Jira": "`strelton.ops.notifications`",
    "Kubernetes": "`strelton.ops.kube_health`",
    "LangChain": "`strelton.ai.langchain`",
    "LangGraph": "`strelton.ai.langchain`",
    "Linear": "`strelton.ops.notifications`",
    "LlamaIndex": "`strelton.ai.llamaindex`",
    "Milvus": "`strelton.ai.vector_stores`",
    "NATS": "`strelton.integrations.messaging_auto`",
    "OpenAI": "`strelton.ai.ai`",
    "OpenAI Agents": "`strelton.ai.agent_frameworks`",
    "PagerDuty": "`strelton.ops.notifications`",
    "Pinecone": "`strelton.ai.vector_stores`",
    "Prefect": "`strelton.integrations.orchestration_auto`",
    "PydanticAI": "`strelton.ai.agent_frameworks`",
    "Qdrant": "`strelton.ai.vector_stores`",
    "Semantic Kernel": "`strelton.ai.agent_frameworks`",
    "Slack": "`strelton.ops.notifications`",
    "Teams": "`strelton.ops.notifications`",
    "Temporal": "`strelton.integrations.orchestration_auto`",
    "Weaviate": "`strelton.ai.vector_stores`",
}


def _integrations_document() -> str:
    lines = [
        "# Integration index",
        "",
        "Generated from the package integration modules and the provider map in "
        "`tools/gen_reference.py`.",
        "",
        "## Provider coverage",
        "",
        "| Provider | Implementation |",
        "|---|---|",
    ]
    for provider, module in sorted(PROVIDER_MODULES.items()):
        lines.append(f"| {provider} | {module} |")
    lines += [
        "",
        "## Modules",
        "",
        "| Module | Exported names |",
        "|---|---|",
    ]
    root = ROOT / "packages" / "strelton" / "integrations"
    for path in sorted(root.glob("*.py")):
        if path.name == "__init__.py":
            continue
        names = _exports(path)
        exported = ", ".join(f"`{name}`" for name in names) if names else "—"
        lines.append(f"| `strelton.integrations.{path.stem}` | {exported} |")
    lines.append("")
    return "\n".join(lines)


def _documents() -> dict[Path, str]:
    return {
        REFERENCE / "CONFIG.md": _config_document(),
        REFERENCE / "API.md": _api_document(),
        REFERENCE / "INTEGRATIONS.md": _integrations_document(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-gen-reference")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    documents = _documents()
    if args.write:
        REFERENCE.mkdir(parents=True, exist_ok=True)
        for path, text in documents.items():
            path.write_text(text, encoding="utf-8")
        if args.json:
            print(json.dumps({"written": sorted(path.name for path in documents)}))
        else:
            print(f"wrote {len(documents)} reference documents")
        return 0
    results = {
        path.name: path.exists() and path.read_text(encoding="utf-8") == text
        for path, text in documents.items()
    }
    if args.json:
        print(json.dumps(results, sort_keys=True))
    else:
        for name, current in results.items():
            print(f"{name}: {'current' if current else 'stale'}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
