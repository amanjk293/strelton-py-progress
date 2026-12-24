from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

_SEVERITY = {"info": 0, "warning": 1, "error": 2, "critical": 3}


@dataclass(frozen=True)
class Alert:
    title: str
    message: str = ""
    severity: str = "error"
    fingerprint: str = ""
    url: str = ""
    tags: Mapping[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "message": self.message,
            "severity": self.severity,
            "fingerprint": self.fingerprint or self.title,
            "url": self.url,
            "tags": dict(self.tags),
        }


@dataclass(frozen=True)
class NotificationResult:
    target: str
    ok: bool
    status: Optional[int] = None
    error: str = ""


def _post_json(
    url: str,
    payload: dict[str, Any],
    headers: Mapping[str, str],
    timeout: float,
) -> tuple[int, str]:
    import urllib.request
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **dict(headers)},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")


class WebhookNotifier:
    def __init__(
        self,
        url: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        timeout: float = 5.0,
        transport: Optional[Callable[..., tuple[int, str]]] = None,
    ) -> None:
        self.url = url
        self.headers = dict(headers or {})
        self.timeout = timeout
        self._transport = transport or _post_json

    def payload(self, alert: Alert) -> dict[str, Any]:
        return alert.as_dict()

    def send(self, alert: Alert) -> NotificationResult:
        try:
            status, body = self._transport(
                self.url,
                self.payload(alert),
                self.headers,
                self.timeout,
            )
        except Exception as exc:
            return NotificationResult(type(self).__name__, False, error=str(exc))
        ok = 200 <= status < 300
        return NotificationResult(
            type(self).__name__,
            ok,
            status=status,
            error="" if ok else body,
        )


class SlackNotifier(WebhookNotifier):
    def payload(self, alert: Alert) -> dict[str, Any]:
        text = f"*{alert.title}*"
        if alert.message:
            text += f"\n{alert.message}"
        if alert.url:
            text += f"\n{alert.url}"
        return {"text": text}


class TeamsNotifier(WebhookNotifier):
    def payload(self, alert: Alert) -> dict[str, Any]:
        color = {
            "info": "0078D4",
            "warning": "FFB900",
            "error": "D13438",
            "critical": "A4262C",
        }.get(alert.severity, "D13438")
        return {
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": alert.title,
            "themeColor": color,
            "title": alert.title,
            "text": alert.message,
            "potentialAction": (
                [
                    {
                        "@type": "OpenUri",
                        "name": "Open",
                        "targets": [{"os": "default", "uri": alert.url}],
                    }
                ]
                if alert.url
                else []
            ),
        }


class DiscordNotifier(WebhookNotifier):
    def payload(self, alert: Alert) -> dict[str, Any]:
        content = f"**{alert.title}**"
        if alert.message:
            content += f"\n{alert.message}"
        if alert.url:
            content += f"\n{alert.url}"
        return {"content": content}


class PagerDutyNotifier(WebhookNotifier):
    def __init__(
        self,
        routing_key: str,
        *,
        url: str = "https://events.pagerduty.com/v2/enqueue",
        source: str = "strelton",
        **kwargs: Any,
    ) -> None:
        super().__init__(url, **kwargs)
        self.routing_key = routing_key
        self.source = source

    def payload(self, alert: Alert) -> dict[str, Any]:
        return {
            "routing_key": self.routing_key,
            "event_action": "trigger",
            "dedup_key": alert.fingerprint or alert.title,
            "payload": {
                "summary": alert.title,
                "source": self.source,
                "severity": alert.severity
                if alert.severity in _SEVERITY
                else "error",
                "custom_details": {
                    "message": alert.message,
                    "url": alert.url,
                    "tags": dict(alert.tags),
                },
            },
        }


class GitHubIssueNotifier(WebhookNotifier):
    def __init__(
        self,
        token: str,
        repo: str,
        *,
        labels: Optional[list[str]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            f"https://api.github.com/repos/{repo}/issues",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
            },
            **kwargs,
        )
        self.labels = list(labels or [])

    def payload(self, alert: Alert) -> dict[str, Any]:
        body = alert.message
        if alert.url:
            body += f"\n\n{alert.url}"
        return {
            "title": alert.title,
            "body": body,
            "labels": self.labels,
        }


class GitLabIssueNotifier(WebhookNotifier):
    def __init__(
        self,
        token: str,
        project: str,
        *,
        base_url: str = "https://gitlab.com",
        labels: Optional[list[str]] = None,
        **kwargs: Any,
    ) -> None:
        project_id = urllib.parse.quote(project, safe="")
        super().__init__(
            f"{base_url.rstrip('/')}/api/v4/projects/{project_id}/issues",
            headers={"PRIVATE-TOKEN": token},
            **kwargs,
        )
        self.labels = list(labels or [])

    def payload(self, alert: Alert) -> dict[str, Any]:
        description = alert.message
        if alert.url:
            description += f"\n\n{alert.url}"
        return {
            "title": alert.title,
            "description": description,
            "labels": ",".join(self.labels),
        }


class JiraIssueNotifier(WebhookNotifier):
    def __init__(
        self,
        base_url: str,
        email: str,
        token: str,
        project: str,
        *,
        issue_type: str = "Task",
        **kwargs: Any,
    ) -> None:
        credentials = base64.b64encode(f"{email}:{token}".encode()).decode()
        super().__init__(
            f"{base_url.rstrip('/')}/rest/api/2/issue",
            headers={"Authorization": f"Basic {credentials}"},
            **kwargs,
        )
        self.project = project
        self.issue_type = issue_type

    def payload(self, alert: Alert) -> dict[str, Any]:
        description = alert.message
        if alert.url:
            description += f"\n\n{alert.url}"
        return {
            "fields": {
                "project": {"key": self.project},
                "summary": alert.title,
                "description": description,
                "issuetype": {"name": self.issue_type},
            }
        }


class LinearIssueNotifier(WebhookNotifier):
    def __init__(
        self,
        api_key: str,
        team_id: str,
        *,
        title_prefix: str = "",
        **kwargs: Any,
    ) -> None:
        super().__init__(
            "https://api.linear.app/graphql",
            headers={"Authorization": api_key},
            **kwargs,
        )
        self.team_id = team_id
        self.title_prefix = title_prefix

    def payload(self, alert: Alert) -> dict[str, Any]:
        description = alert.message
        if alert.url:
            description += f"\n\n{alert.url}"
        return {
            "query": (
                "mutation CreateIssue($input: IssueCreateInput!) "
                "{ issueCreate(input: $input) { success issue { id } } }"
            ),
            "variables": {
                "input": {
                    "teamId": self.team_id,
                    "title": f"{self.title_prefix}{alert.title}",
                    "description": description,
                }
            },
        }


class AlertRouter:
    def __init__(
        self,
        notifiers: list[WebhookNotifier],
        *,
        min_severity: str = "warning",
        dedupe_window: float = 300.0,
    ) -> None:
        self.notifiers = notifiers
        self.min_severity = min_severity
        self.dedupe_window = max(0.0, dedupe_window)
        self._seen: dict[str, float] = {}

    def send(
        self,
        alert: Alert,
        *,
        now: Optional[float] = None,
    ) -> list[NotificationResult]:
        if _SEVERITY.get(alert.severity, 2) < _SEVERITY.get(self.min_severity, 1):
            return []
        current = time.monotonic() if now is None else now
        key = alert.fingerprint or alert.title
        last = self._seen.get(key)
        if last is not None and current - last < self.dedupe_window:
            return []
        self._seen[key] = current
        return [notifier.send(alert) for notifier in self.notifiers]

    def reset(self) -> None:
        self._seen.clear()


__all__ = [
    "Alert",
    "AlertRouter",
    "DiscordNotifier",
    "GitHubIssueNotifier",
    "GitLabIssueNotifier",
    "JiraIssueNotifier",
    "LinearIssueNotifier",
    "NotificationResult",
    "PagerDutyNotifier",
    "SlackNotifier",
    "TeamsNotifier",
    "WebhookNotifier",
]
