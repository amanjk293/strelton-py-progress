from __future__ import annotations

import time

from strelton.server import (
    AlertManager,
    AlertRule,
    AuthStore,
    Dashboard,
    IssueStore,
    LogStore,
    MetricStore,
    QuotaManager,
    StatusPage,
    TraceStore,
    triage,
)


def _event(message="failure", **extra):
    return {"event_type": "exception", "type": "ValueError", "message": message, **extra}


def test_issue_lifecycle_search_and_regression():
    store = IssueStore()
    issue = store.ingest(_event(user={"id": "u1"}, release="1.0", environment="prod"))
    assert issue.count == 1 and issue.users == {"u1"}
    store.set_status(issue.id, "resolved")
    reopened = store.ingest(_event(user={"id": "u2"}))
    assert reopened.id == issue.id
    assert reopened.status == "open" and reopened.regressions == 1
    store.assign(issue.id, "ana")
    store.comment(issue.id, "ana", "looking")
    store.link(issue.id, "https://x")
    assert store.search("status:open release:1.0")[0].id == issue.id
    assert store.search(text="failure")[0].assignee == "ana"


def test_alerts_dashboards_traces_logs_metrics_quota_auth_and_triage():
    store = IssueStore()
    issue = store.ingest(_event())
    fired = []
    alerts = AlertManager()
    alerts.add(AlertRule("new", [fired.append], dedupe_seconds=0))
    assert alerts.evaluate(issue)
    assert fired and alerts.test(AlertRule("new", [fired.append]))

    assert Dashboard.percentiles([1, 2, 3])["p99"] == 3
    assert Dashboard.error_rate([_event(), {"event_type": "log"}]) == 0.5
    assert Dashboard.apdex([0.1, 0.2]) == 1.0
    assert Dashboard.slo_burn(1, 1000) > 0

    traces = TraceStore()
    traces.add({"trace_id": "t1", "name": "root", "start_timestamp": 2})
    traces.add({"trace_id": "t1", "name": "child", "start_timestamp": 1})
    assert [span["name"] for span in traces.get("t1")] == ["child", "root"]

    logs = LogStore()
    logs.add({"level": "error", "message": "bad"})
    assert logs.query(level="error", text="bad")

    metrics = MetricStore()
    metrics.add({"name": "cpu", "timestamp": 1, "value": 0.5})
    assert metrics.series("cpu") == [(1.0, 0.5)]

    quota = QuotaManager(limit=2)
    assert quota.record("p", 2) and not quota.record("p")
    assert quota.usage("p") == {"used": 2, "limit": 2}

    auth = AuthStore()
    auth.add_org("o", ["team"])
    auth.add_project("o", "p")
    auth.add_token("secret", ["events:read"])
    assert auth.authorize("secret", "events:read")
    assert not auth.authorize("secret", "events:write")
    assert triage(issue)["priority"] == "medium"


def test_cron_monitoring_and_status_page():
    from strelton.server import CronStore, StatusPage

    cron = CronStore()
    cron.check_in("nightly", "ok", 2.0, now=100)
    assert not cron.missed("nightly", 10, now=105)
    assert cron.missed("nightly", 10, now=120)
    assert cron.history("nightly")[0]["duration"] == 2.0

    page = StatusPage()
    page.set("api", "ok")
    assert page.healthy()
    page.incident("degraded", "investigating")
    assert page.incidents


def test_synthetic_checks_and_anomaly_detection():
    from strelton.server import AnomalyDetector, SyntheticCheck

    check = SyntheticCheck("api", "https://example.invalid")
    assert check.run(lambda url, timeout: 200)["ok"]
    assert not check.run(lambda url, timeout: 500)["ok"]

    detector = AnomalyDetector(z_threshold=2.0)
    for value in [1, 1, 1, 1, 1]:
        detector.observe("latency", value)
    assert detector.observe("latency", 100)
    assert detector.baseline("latency")["count"] == 6


def test_sqlite_storage_retention_and_projects():
    from strelton.server import SQLiteStorage

    storage = SQLiteStorage()
    try:
        storage.put({"message": "one"}, project="a")
        storage.put({"message": "two"}, project="b")
        assert storage.count() == 2
        assert storage.list("a")[0]["message"] == "one"
        assert storage.purge_before(0) == 0
        assert storage.purge_before(10**12) == 2
    finally:
        storage.close()


def test_issue_merge_activity_and_release_health():
    from strelton.server import ReleaseStore

    store = IssueStore()
    primary = store.ingest(_event("primary", user={"id": "u1"}))
    duplicate = store.ingest(_event("duplicate", user={"id": "u2"}))
    store.comment(primary.id, "ana", "triaged")
    merged = store.merge(primary.id, [duplicate.id])
    assert merged.count == 2
    assert merged.users == {"u1", "u2"}
    assert store.get(duplicate.id).status == "merged"
    assert store.get(duplicate.id).merged_into == primary.id
    assert [entry["kind"] for entry in store.activity(primary.id)] == ["state", "comment"]

    releases = ReleaseStore()
    releases.add("1.0", commit="a" * 40, deployed_at=100)
    releases.add("1.1", commit="b" * 40, deployed_at=200)
    releases.record_session("1.0", user="u1", crashed=True)
    releases.record_session("1.0", user="u2")
    releases.record_session("1.1", user="u1")
    comparison = releases.compare("1.0", "1.1")
    assert comparison["crash_free_sessions_delta"] > 0
    assert releases.list()[0]["version"] == "1.1"


def test_alert_maintenance_retries_and_escalation():
    store = IssueStore()
    issue = store.ingest(_event())
    attempts: list[int] = []

    def flaky(event):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("transient")

    escalated: list[dict] = []
    alerts = AlertManager()
    alerts.add_maintenance(time.time() - 1, time.time() + 60, "change window")
    rule = AlertRule("new", [flaky], dedupe_seconds=0, retries=1, escalation=[escalated.append])
    alerts.add(rule)
    assert alerts.evaluate(issue) == []
    alerts.maintenance.clear()
    fired = alerts.evaluate(issue)
    assert fired and fired[0]["delivered"] == [True]
    assert fired[0]["escalated"] == [True]
    assert len(attempts) == 2
    assert escalated


def test_dashboard_budget_quota_roles_status_and_audit():
    assert Dashboard.percentiles([1, 2, 3])["p999"] == 3
    assert Dashboard.error_budget_remaining(0, 1000) == 1.0
    assert Dashboard.error_budget_remaining(2, 1000) < 1.0
    assert Dashboard.throughput(100, 2) == 50.0

    quota = QuotaManager(limit=5)
    quota.record("p", 2)
    assert quota.remaining("p") == 3
    quota.reset("p")
    assert quota.usage("p")["used"] == 0

    auth = AuthStore()
    auth.add_token("secret", [])
    auth.add_role("viewer", ["events:read", "issues:read"])
    auth.assign_role("secret", "viewer")
    assert auth.authorize("secret", "events:read")
    assert not auth.authorize("secret", "events:write")
    assert len(auth.audit(1)) == 1

    page = StatusPage()
    page.incident("degraded", "investigating")
    page.update_incident(0, "resolved", "fixed")
    assert page.incidents[0]["status"] == "resolved"
    assert page.incidents[0]["body"] == "fixed"
