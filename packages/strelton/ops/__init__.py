"""Operational helpers: Kubernetes health, alert routing and threat signals.

The re-exports are lazy on purpose. `strelton.init` imports `kube_health` to register its
import hook, and an eager `__init__` there would drag the notifier stack (and with it
`urllib.request`, `http.client` and `ssl`) into every process that never sends a single alert.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .kube_health import (
        KubeHealth,
        collect_kube_health,
        install_kubernetes_instrumentation,
        kube_health_event,
        summarize_pods,
    )
    from .notifications import (
        Alert,
        AlertRouter,
        DiscordNotifier,
        GitHubIssueNotifier,
        GitLabIssueNotifier,
        JiraIssueNotifier,
        LinearIssueNotifier,
        NotificationResult,
        PagerDutyNotifier,
        SlackNotifier,
        TeamsNotifier,
        WebhookNotifier,
    )
    from .threat_signals import (
        ThreatSignal,
        ThreatSignalMonitor,
    )

_EXPORTS = {
    "KubeHealth": "kube_health",
    "collect_kube_health": "kube_health",
    "install_kubernetes_instrumentation": "kube_health",
    "kube_health_event": "kube_health",
    "summarize_pods": "kube_health",
    "Alert": "notifications",
    "AlertRouter": "notifications",
    "DiscordNotifier": "notifications",
    "GitHubIssueNotifier": "notifications",
    "GitLabIssueNotifier": "notifications",
    "JiraIssueNotifier": "notifications",
    "LinearIssueNotifier": "notifications",
    "NotificationResult": "notifications",
    "PagerDutyNotifier": "notifications",
    "SlackNotifier": "notifications",
    "TeamsNotifier": "notifications",
    "WebhookNotifier": "notifications",
    "ThreatSignal": "threat_signals",
    "ThreatSignalMonitor": "threat_signals",
}

__all__ = [
    "Alert",
    "AlertRouter",
    "DiscordNotifier",
    "GitHubIssueNotifier",
    "GitLabIssueNotifier",
    "JiraIssueNotifier",
    "KubeHealth",
    "LinearIssueNotifier",
    "NotificationResult",
    "PagerDutyNotifier",
    "SlackNotifier",
    "TeamsNotifier",
    "ThreatSignal",
    "ThreatSignalMonitor",
    "WebhookNotifier",
    "collect_kube_health",
    "install_kubernetes_instrumentation",
    "kube_health_event",
    "summarize_pods",
]


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{module_name}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
