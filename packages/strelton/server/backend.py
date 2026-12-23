
from __future__ import annotations

import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional


def _fingerprint(event: dict[str, Any]) -> str:
    explicit = event.get("fingerprint")
    if explicit:
        if isinstance(explicit, (list, tuple)):
            return "|".join(str(item) for item in explicit)
        return str(explicit)
    exception = event.get("exception")
    if isinstance(exception, dict) and exception.get("values"):
        first = exception["values"][-1]
        transaction = event.get("transaction", "")
        return f"{first.get('type')}:{first.get('value')}:{transaction}"
    event_type = event.get("type") or event.get("event_type")
    message = event.get("message", "")
    transaction = event.get("transaction", "")
    return f"{event_type}:{message}:{transaction}"


def _title(event: dict[str, Any]) -> str:
    exception = event.get("exception")
    if isinstance(exception, dict) and exception.get("values"):
        first = exception["values"][-1]
        return f"{first.get('type')}: {first.get('value')}"
    return str(event.get("message") or event.get("type") or "event")


@dataclass
class Issue:
    id: str
    fingerprint: str
    title: str
    first_seen: float
    last_seen: float
    count: int = 0
    users: set[str] = field(default_factory=set)
    releases: set[str] = field(default_factory=set)
    environments: set[str] = field(default_factory=set)
    status: str = "open"
    assignee: Optional[str] = None
    comments: list[dict[str, Any]] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    regressions: int = 0
    merged_into: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "fingerprint": self.fingerprint,
            "title": self.title,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "count": self.count,
            "users": sorted(self.users),
            "releases": sorted(self.releases),
            "environments": sorted(self.environments),
            "status": self.status,
            "assignee": self.assignee,
            "comments": list(self.comments),
            "links": list(self.links),
            "regressions": self.regressions,
            "merged_into": self.merged_into,
        }


class IssueStore:
    def __init__(self) -> None:
        self._issues: dict[str, Issue] = {}
        self._by_fingerprint: dict[str, str] = {}
        self._saved: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def ingest(self, event: dict[str, Any], now: Optional[float] = None) -> Issue:
        timestamp = time.time() if now is None else now
        fingerprint = _fingerprint(event)
        with self._lock:
            issue_id = self._by_fingerprint.get(fingerprint)
            if issue_id is None:
                issue_id = f"issue-{len(self._issues) + 1}"
                issue = Issue(issue_id, fingerprint, _title(event), timestamp, timestamp)
                self._issues[issue_id] = issue
                self._by_fingerprint[fingerprint] = issue_id
            issue = self._issues[issue_id]
            if issue.status in {"resolved", "ignored"}:
                issue.status = "open"
                issue.regressions += 1
            issue.count += 1
            issue.last_seen = timestamp
            user = event.get("user") or {}
            if isinstance(user, dict) and user.get("id") is not None:
                issue.users.add(str(user["id"]))
            if event.get("release"):
                issue.releases.add(str(event["release"]))
            if event.get("environment"):
                issue.environments.add(str(event["environment"]))
            return issue

    def get(self, issue_id: str) -> Optional[Issue]:
        return self._issues.get(issue_id)

    def set_status(self, issue_id: str, status: str) -> Issue:
        if status not in {"open", "resolved", "ignored"}:
            raise ValueError("status must be open, resolved or ignored")
        issue = self._issues[issue_id]
        issue.status = status
        return issue

    def assign(self, issue_id: str, owner: str) -> Issue:
        issue = self._issues[issue_id]
        issue.assignee = owner
        return issue

    def comment(self, issue_id: str, author: str, body: str) -> Issue:
        issue = self._issues[issue_id]
        issue.comments.append({"author": author, "body": body, "at": time.time()})
        return issue

    def link(self, issue_id: str, url: str) -> Issue:
        issue = self._issues[issue_id]
        issue.links.append(url)
        return issue

    def merge(self, primary_id: str, duplicate_ids: Iterable[str]) -> Issue:
        primary = self._issues[primary_id]
        for duplicate_id in duplicate_ids:
            if duplicate_id == primary_id:
                continue
            duplicate = self._issues[duplicate_id]
            primary.count += duplicate.count
            primary.users |= duplicate.users
            primary.releases |= duplicate.releases
            primary.environments |= duplicate.environments
            primary.comments.extend(duplicate.comments)
            primary.links.extend(duplicate.links)
            primary.regressions += duplicate.regressions
            duplicate.status = "merged"
            duplicate.merged_into = primary_id
            self._by_fingerprint[duplicate.fingerprint] = primary_id
        return primary

    def activity(self, issue_id: str) -> list[dict[str, Any]]:
        issue = self._issues[issue_id]
        entries = [
            {"kind": "comment", **comment} for comment in issue.comments
        ]
        entries.append(
            {
                "kind": "state",
                "status": issue.status,
                "assignee": issue.assignee,
                "at": issue.last_seen,
            }
        )
        return sorted(entries, key=lambda item: float(item.get("at", 0.0)))

    def save_search(self, name: str, **filters: Any) -> None:
        self._saved[name] = dict(filters)

    def search(self, query: Optional[str] = None, **filters: Any) -> list[Issue]:
        merged = dict(filters)
        if query:
            for token in query.split():
                if ":" in token:
                    key, value = token.split(":", 1)
                    merged[key] = value
                else:
                    merged.setdefault("text", token)
        results = [issue for issue in self._issues.values() if self._matches(issue, merged)]
        return sorted(results, key=lambda item: item.last_seen, reverse=True)

    def _matches(self, issue: Issue, filters: dict[str, Any]) -> bool:
        data = issue.to_dict()
        for key, value in filters.items():
            if key == "text":
                if str(value).lower() not in issue.title.lower():
                    return False
            elif key == "tag":
                if str(value) not in issue.fingerprint and str(value) not in issue.title:
                    return False
            elif key in {"release", "environment"}:
                if str(value) not in data[f"{key}s"]:
                    return False
            elif key in data and data[key] != value:
                return False
        return True


@dataclass
class AlertRule:
    kind: str
    channels: list[Callable[[dict[str, Any]], Any]]
    threshold: float = 0.0
    quiet_hours: tuple[int, int] = (0, 0)
    dedupe_seconds: float = 300.0
    last_fired: float = 0.0
    retries: int = 0
    escalation: list[Callable[[dict[str, Any]], Any]] = field(default_factory=list)


@dataclass
class MaintenanceWindow:
    start: float
    end: float
    reason: str = ""


class AlertManager:
    def __init__(self) -> None:
        self.rules: list[AlertRule] = []
        self.history: list[dict[str, Any]] = []
        self.maintenance: list[MaintenanceWindow] = []

    def add_maintenance(self, start: float, end: float, reason: str = "") -> MaintenanceWindow:
        window = MaintenanceWindow(start, end, reason)
        self.maintenance.append(window)
        return window

    def _maintenance(self, now: float) -> bool:
        return any(window.start <= now < window.end for window in self.maintenance)

    def _notify(
        self,
        channel: Callable[[dict[str, Any]], Any],
        event: dict[str, Any],
        retries: int,
    ) -> bool:
        for attempt in range(max(0, retries) + 1):
            try:
                channel(event)
                return True
            except Exception:
                if attempt >= retries:
                    return False
        return False

    def add(self, rule: AlertRule) -> AlertRule:
        self.rules.append(rule)
        return rule

    def _quiet(self, rule: AlertRule, now: float) -> bool:
        start, end = rule.quiet_hours
        if start == end:
            return False
        hour = time.localtime(now).tm_hour
        return start <= hour < end if start < end else hour >= start or hour < end

    def evaluate(
        self, issue: Issue, now: Optional[float] = None, rate: Optional[float] = None
    ) -> list[dict[str, Any]]:
        moment = time.time() if now is None else now
        fired: list[dict[str, Any]] = []
        if self._maintenance(moment):
            return fired
        for rule in self.rules:
            if self._quiet(rule, moment):
                continue
            if moment - rule.last_fired < rule.dedupe_seconds:
                continue
            if rule.kind == "new":
                triggered = issue.count == 1
            elif rule.kind == "regression":
                triggered = issue.regressions > 0 and issue.status == "open"
            elif rule.kind == "spike":
                triggered = rate is not None and rate >= rule.threshold
            elif rule.kind == "threshold":
                triggered = issue.count >= rule.threshold
            else:
                triggered = False
            if not triggered:
                continue
            event = {"rule": rule.kind, "issue": issue.to_dict(), "at": moment}
            delivered = [
                self._notify(channel, event, rule.retries) for channel in rule.channels
            ]
            escalated = [
                self._notify(channel, event, rule.retries) for channel in rule.escalation
            ]
            event["delivered"] = delivered
            event["escalated"] = escalated
            rule.last_fired = moment
            self.history.append(event)
            fired.append(event)
        return fired

    def test(self, rule: AlertRule) -> dict[str, Any]:
        event = {"rule": rule.kind, "test": True, "at": time.time()}
        for channel in rule.channels:
            channel(event)
        return event


class Dashboard:
    @staticmethod
    def percentiles(values: Iterable[float]) -> dict[str, float]:
        ordered = sorted(values)
        if not ordered:
            return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "p999": 0.0}

        def at(q: float) -> float:
            return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * q))]

        return {
            "p50": at(0.50),
            "p95": at(0.95),
            "p99": at(0.99),
            "p999": at(0.999),
        }

    @staticmethod
    def error_rate(events: list[dict[str, Any]]) -> float:
        if not events:
            return 0.0
        errors = sum(
            1 for event in events if event.get("event_type") in {"exception", "error"}
        )
        return errors / len(events)

    @staticmethod
    def apdex(durations: list[float], target: float = 0.3) -> float:
        if not durations:
            return 1.0
        satisfied = sum(1 for value in durations if value <= target)
        tolerated = sum(1 for value in durations if target < value <= target * 4)
        return (satisfied + tolerated / 2) / len(durations)

    @staticmethod
    def slo_burn(errors: int, total: int, objective: float = 0.999) -> float:
        if total <= 0:
            return 0.0
        allowed = max(1e-9, (1 - objective) * total)
        return errors / allowed

    @staticmethod
    def error_budget_remaining(errors: int, total: int, objective: float = 0.999) -> float:
        if total <= 0:
            return 1.0
        allowed = max(0.0, (1 - objective) * total)
        return max(0.0, (allowed - errors) / allowed) if allowed else 0.0

    @staticmethod
    def throughput(events: int, seconds: float) -> float:
        return events / seconds if seconds > 0 else 0.0


class TraceStore:
    def __init__(self) -> None:
        self._spans: dict[str, list[dict[str, Any]]] = {}

    def add(self, span: dict[str, Any]) -> None:
        trace = str(span.get("trace_id") or span.get("trace") or "unknown")
        self._spans.setdefault(trace, []).append(span)

    def get(self, trace_id: str) -> list[dict[str, Any]]:
        return sorted(
            self._spans.get(trace_id, []),
            key=lambda item: item.get("start_timestamp", 0),
        )


class LogStore:
    def __init__(self) -> None:
        self._logs: list[dict[str, Any]] = []

    def add(self, log: dict[str, Any]) -> None:
        self._logs.append(log)

    def query(
        self, level: Optional[str] = None, text: Optional[str] = None
    ) -> list[dict[str, Any]]:
        return [
            item
            for item in self._logs
            if (level is None or item.get("level") == level)
            and (text is None or text.lower() in str(item.get("message", "")).lower())
        ]


class MetricStore:
    def __init__(self) -> None:
        self._metrics: list[dict[str, Any]] = []

    def add(self, metric: dict[str, Any]) -> None:
        self._metrics.append(metric)

    def series(self, name: str) -> list[tuple[float, float]]:
        return [
            (float(item.get("timestamp", 0.0)), float(item.get("value", 0.0)))
            for item in self._metrics
            if item.get("name") == name
        ]


@dataclass
class Release:
    version: str
    commit: str = ""
    environment: str = ""
    deployed_at: float = field(default_factory=time.time)
    sessions: int = 0
    crash_sessions: int = 0
    users: set[str] = field(default_factory=set)
    crash_users: set[str] = field(default_factory=set)

    @property
    def crash_free_sessions(self) -> float:
        return 1.0 if self.sessions == 0 else 1.0 - self.crash_sessions / self.sessions

    @property
    def crash_free_users(self) -> float:
        return 1.0 if not self.users else 1.0 - len(self.crash_users) / len(self.users)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "commit": self.commit,
            "environment": self.environment,
            "deployed_at": self.deployed_at,
            "sessions": self.sessions,
            "crash_sessions": self.crash_sessions,
            "users": len(self.users),
            "crash_users": len(self.crash_users),
            "crash_free_sessions": round(self.crash_free_sessions, 6),
            "crash_free_users": round(self.crash_free_users, 6),
        }


class ReleaseStore:
    def __init__(self) -> None:
        self._releases: dict[str, Release] = {}

    def add(
        self,
        version: str,
        *,
        commit: str = "",
        environment: str = "",
        deployed_at: Optional[float] = None,
    ) -> Release:
        release = Release(
            version,
            commit=commit,
            environment=environment,
            deployed_at=time.time() if deployed_at is None else deployed_at,
        )
        self._releases[version] = release
        return release

    def get(self, version: str) -> Optional[Release]:
        return self._releases.get(version)

    def record_session(
        self,
        version: str,
        *,
        user: Optional[str] = None,
        crashed: bool = False,
    ) -> Release:
        release = self._releases[version]
        release.sessions += 1
        if user:
            release.users.add(str(user))
        if crashed:
            release.crash_sessions += 1
            if user:
                release.crash_users.add(str(user))
        return release

    def compare(self, older: str, newer: str) -> dict[str, Any]:
        left = self._releases[older].to_dict()
        right = self._releases[newer].to_dict()
        return {
            "older": left,
            "newer": right,
            "crash_free_sessions_delta": round(
                right["crash_free_sessions"] - left["crash_free_sessions"], 6
            ),
            "crash_free_users_delta": round(
                right["crash_free_users"] - left["crash_free_users"], 6
            ),
        }

    def list(self) -> list[dict[str, Any]]:
        return [
            release.to_dict()
            for release in sorted(
                self._releases.values(), key=lambda item: item.deployed_at, reverse=True
            )
        ]


class Ownership:
    @staticmethod
    def from_event(event: dict[str, Any]) -> dict[str, Any]:
        commit = event.get("commit") or {}
        if not isinstance(commit, dict):
            commit = {}
        return {
            "commit": commit.get("id") or event.get("commit_id"),
            "author": commit.get("author") or event.get("author"),
        }

    @staticmethod
    def from_codeowners(path: str, root: str = ".") -> list[str]:
        import fnmatch

        codeowners = Path(root) / ".github" / "CODEOWNERS"
        if not codeowners.exists():
            codeowners = Path(root) / "CODEOWNERS"
        if not codeowners.exists():
            return []
        owners: list[str] = []
        for line in codeowners.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            pattern = parts[0]
            if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, pattern.lstrip("/")):
                owners = parts[1:]
        return owners


class QuotaManager:
    def __init__(self, limit: int = 10_000, retention_days: int = 30) -> None:
        self.limit = limit
        self.retention_days = retention_days
        self._usage: dict[str, int] = {}

    def allow(self, project: str, count: int = 1) -> bool:
        return self._usage.get(project, 0) + count <= self.limit

    def record(self, project: str, count: int = 1) -> bool:
        if not self.allow(project, count):
            return False
        self._usage[project] = self._usage.get(project, 0) + count
        return True

    def usage(self, project: str) -> dict[str, int]:
        return {"used": self._usage.get(project, 0), "limit": self.limit}

    def remaining(self, project: str) -> int:
        return max(0, self.limit - self._usage.get(project, 0))

    def reset(self, project: Optional[str] = None) -> None:
        if project is None:
            self._usage.clear()
        else:
            self._usage.pop(project, None)


class AuthStore:
    def __init__(self) -> None:
        self.orgs: dict[str, dict[str, Any]] = {}
        self.tokens: dict[str, set[str]] = {}
        self.token_roles: dict[str, set[str]] = {}
        self.roles: dict[str, set[str]] = {}
        self.audit_log: list[dict[str, Any]] = []

    def add_org(self, org: str, teams: Optional[list[str]] = None) -> None:
        self.orgs[org] = {"teams": list(teams or []), "projects": []}

    def add_project(self, org: str, project: str) -> None:
        self.orgs[org]["projects"].append(project)

    def add_token(self, token: str, scopes: Iterable[str]) -> None:
        self.tokens[token] = set(scopes)

    def add_role(self, role: str, scopes: Iterable[str]) -> None:
        self.roles[role] = set(scopes)

    def assign_role(self, token: str, role: str) -> None:
        self.token_roles.setdefault(token, set()).add(role)

    def granted_scopes(self, token: str) -> set[str]:
        scopes = set(self.tokens.get(token, set()))
        for role in self.token_roles.get(token, set()):
            scopes |= self.roles.get(role, set())
        return scopes

    def authorize(self, token: str, scope: str) -> bool:
        granted = self.granted_scopes(token)
        allowed = scope in granted or "*" in granted
        self.audit_log.append(
            {"token": token[-4:], "scope": scope, "allowed": allowed, "at": time.time()}
        )
        return allowed

    def audit(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.audit_log[-max(0, limit) :]


def triage(issue: Issue, known: Optional[list[Issue]] = None) -> dict[str, Any]:
    suggestions: dict[str, Any] = {
        "priority": "medium",
        "owner": issue.assignee,
        "duplicates": [],
    }
    text = issue.title.lower()
    if any(word in text for word in ("timeout", "deadlock", "oom", "memoryerror")):
        suggestions["priority"] = "high"
    if issue.count > 100:
        suggestions["priority"] = "high"
    for other in known or []:
        if other.id != issue.id and other.fingerprint == issue.fingerprint:
            suggestions["duplicates"].append(other.id)
    return suggestions


class CronStore:
    def __init__(self) -> None:
        self._checks: dict[str, list[dict[str, Any]]] = {}

    def check_in(
        self,
        monitor: str,
        status: str = "ok",
        duration: float = 0.0,
        now: Optional[float] = None,
    ) -> dict[str, Any]:
        entry = {
            "monitor": monitor,
            "status": status,
            "duration": duration,
            "at": time.time() if now is None else now,
        }
        self._checks.setdefault(monitor, []).append(entry)
        return entry

    def history(self, monitor: str) -> list[dict[str, Any]]:
        return list(self._checks.get(monitor, []))

    def missed(self, monitor: str, every: float, now: Optional[float] = None) -> bool:
        history = self._checks.get(monitor, [])
        if not history:
            return True
        moment = time.time() if now is None else now
        return bool(moment - history[-1]["at"] > every)


class StatusPage:
    def __init__(self) -> None:
        self.components: dict[str, str] = {}
        self.incidents: list[dict[str, Any]] = []

    def set(self, component: str, status: str) -> None:
        self.components[component] = status

    def incident(self, title: str, status: str, body: str = "") -> dict[str, Any]:
        entry = {"title": title, "status": status, "body": body, "at": time.time()}
        self.incidents.append(entry)
        return entry

    def update_incident(
        self, index: int, status: str, body: Optional[str] = None
    ) -> dict[str, Any]:
        entry = self.incidents[index]
        entry["status"] = status
        if body is not None:
            entry["body"] = body
        entry["updated_at"] = time.time()
        return entry

    def healthy(self) -> bool:
        return all(value == "ok" for value in self.components.values())


class SyntheticCheck:
    def __init__(self, name: str, url: str, timeout: float = 5.0) -> None:
        self.name = name
        self.url = url
        self.timeout = timeout

    def run(self, fetcher: Optional[Callable[[str, float], Any]] = None) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            if fetcher is None:
                import urllib.request

                with urllib.request.urlopen(self.url, timeout=self.timeout) as response:
                    status = int(getattr(response, "status", 200))
            else:
                result = fetcher(self.url, self.timeout)
                status = int(getattr(result, "status", result if isinstance(result, int) else 200))
            ok = 200 <= status < 400
        except Exception:
            status = 0
            ok = False
        return {
            "name": self.name,
            "url": self.url,
            "ok": ok,
            "status": status,
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }


class AnomalyDetector:
    def __init__(self, window: int = 50, z_threshold: float = 3.0) -> None:
        self.window = window
        self.z_threshold = z_threshold
        self._values: dict[str, list[float]] = {}

    def observe(self, name: str, value: float) -> bool:
        history = self._values.setdefault(name, [])
        anomaly = False
        if len(history) >= 5:
            mean = sum(history) / len(history)
            variance = sum((item - mean) ** 2 for item in history) / len(history)
            stddev = variance**0.5
            if stddev == 0:
                anomaly = value != mean
            else:
                anomaly = abs(value - mean) / stddev >= self.z_threshold
        history.append(float(value))
        del history[: max(0, len(history) - self.window)]
        return anomaly

    def baseline(self, name: str) -> dict[str, float]:
        values = self._values.get(name, [])
        if not values:
            return {"mean": 0.0, "stddev": 0.0, "count": 0.0}
        mean = sum(values) / len(values)
        variance = sum((item - mean) ** 2 for item in values) / len(values)
        return {"mean": mean, "stddev": variance**0.5, "count": float(len(values))}

__all__ = [
    "AlertManager",
    "AlertRule",
    "AnomalyDetector",
    "AuthStore",
    "CronStore",
    "Dashboard",
    "Issue",
    "IssueStore",
    "LogStore",
    "MaintenanceWindow",
    "MetricStore",
    "Ownership",
    "QuotaManager",
    "Release",
    "ReleaseStore",
    "StatusPage",
    "SyntheticCheck",
    "TraceStore",
    "triage",
]
