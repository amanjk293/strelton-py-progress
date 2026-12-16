
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional

from strelton._facade import _INIT_OPTION_ENV, _validate_init_options
from strelton.ops.config_file import load_config


def lint_config(
    values: Optional[Mapping[str, Any]] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
) -> dict[str, Any]:
    source = dict(values or {})
    environment = dict(os.environ if env is None else env)
    errors: list[str] = []
    warnings: list[str] = []
    try:
        _validate_init_options(source, strict=True)
    except (TypeError, ValueError) as exc:
        errors.append(str(exc))
    sample_rate = source.get("sample_rate")
    traces = source.get("traces_sample_rate")
    tracing = source.get("tracing")
    if sample_rate == 0:
        warnings.append("sample_rate=0 disables all error events")
    if traces and tracing is False:
        warnings.append("traces_sample_rate is set but tracing is disabled")
    if source.get("allow_locals") and environment.get("STRELTON_ENVIRONMENT") == "production":
        warnings.append("locals capture is enabled in production")
    if source.get("allow_source_context") and environment.get(
        "STRELTON_ENVIRONMENT"
    ) == "production":
        warnings.append("source context is enabled in production")
    if source.get("debug") and environment.get("STRELTON_ENVIRONMENT") == "production":
        warnings.append("debug logging is enabled in production")
    if source.get("max_breadcrumbs") == 0:
        warnings.append("breadcrumbs are disabled")
    unknown = [
        key for key in source if key not in _INIT_OPTION_ENV and key not in _ALLOWED
    ]
    for key in unknown:
        warnings.append(f"unknown option: {key}")
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "checked": sorted(source),
    }


_ALLOWED = frozenset(
    {
        "allowed_hosts",
        "before_send",
        "before_send_transaction",
        "before_breadcrumb",
        "handler",
        "integrations",
        "remote_config",
        "strict",
        "safe_mode",
        "traces_sampler",
        "profiling",
        "profiles_sample_rate",
        "enable_tracing",
        "send_default_pii",
        "attach_stacktrace",
        "server_name",
        "dist",
    }
)


def lint_file(path: Optional[str] = None) -> dict[str, Any]:
    values = load_config(path=Path(path)) if path else load_config()
    return lint_config(values)

__all__ = ['lint_config', 'lint_file']
