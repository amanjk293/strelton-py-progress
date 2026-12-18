from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Optional

import pytest

from strelton.cloud import (
    AuthorizationError,
    CloudControlPlane,
    CloudError,
    CloudServer,
    NotFoundError,
    RateLimitedError,
    RateLimiter,
    get_region,
    plan_for,
)

CLOCK = 1_700_000_000.0


def _plane(
    path: Any = ":memory:",
    *,
    clock: Any = lambda: CLOCK,
    rate_limit_per_second: int = 0,
) -> CloudControlPlane:
    return CloudControlPlane(
        storage_path=path,
        metadata_path=path,
        admin_token="admin",
        clock=clock,
        rate_limit_per_second=rate_limit_per_second,
        rate_limit_burst=1 if rate_limit_per_second else None,
    )


def _tenant(plane: CloudControlPlane, plan: str = "team") -> tuple[str, str]:
    result = plane.create_tenant("admin", "Acme", "us", plan)
    return str(result["tenant"]["id"]), str(result["admin_token"])


def _project(plane: CloudControlPlane, tenant_id: str, token: str) -> tuple[str, str]:
    result = plane.create_project(token, tenant_id, "web")
    return str(result["project"]["id"]), str(result["api_key"])


def _call(
    server: CloudServer,
    method: str,
    path: str,
    body: Optional[dict[str, Any]] = None,
    token: str = "",
    *,
    admin: bool = False,
    headers: Optional[dict[str, str]] = None,
) -> tuple[int, dict[str, Any], dict[str, str]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(server.url + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Strelton-Admin" if admin else "X-Strelton-Key", token)
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return (
                int(response.status),
                json.loads(response.read().decode("utf-8")),
                dict(response.headers),
            )
    except urllib.error.HTTPError as exc:
        return (
            int(exc.code),
            json.loads(exc.read().decode("utf-8")),
            dict(exc.headers),
        )


def test_metadata_and_events_survive_restart(tmp_path: Any) -> None:
    path = tmp_path / "cloud.db"
    plane = _plane(path)
    tenant_id, tenant_token = _tenant(plane)
    project_id, project_key = _project(plane, tenant_id, tenant_token)
    plane.ingest(project_key, {"event_id": "persist-1", "type": "error"})
    plane.ingest(project_key, {"event_id": "persist-2", "type": "log"})
    plane.close()

    reopened = _plane(path)
    try:
        snapshot = reopened.tenant_snapshot(tenant_token, tenant_id)
        assert snapshot["event_count"] == 2
        assert snapshot["projects"][0]["id"] == project_id
        assert reopened.ingest(
            project_key, {"event_id": "persist-3", "type": "error"}
        )["accepted"] is True
        assert reopened.tenant_snapshot(tenant_token, tenant_id)["event_count"] == 3
    finally:
        reopened.close()


def test_export_and_delete_tenant(tmp_path: Any) -> None:
    path = tmp_path / "cloud.db"
    plane = _plane(path)
    try:
        tenant_id, tenant_token = _tenant(plane)
        _project_id, project_key = _project(plane, tenant_id, tenant_token)
        plane.ingest(project_key, {"event_id": "export-1", "type": "error"})
        exported = plane.export_tenant(tenant_token, tenant_id)
        assert exported["tenant"]["id"] == tenant_id
        assert len(exported["events"]) == 1
        assert any(
            entry["action"] == "tenant.export" for entry in exported["audit"]
        )
        with pytest.raises(CloudError):
            plane.delete_tenant("admin", tenant_id, "wrong")
        deleted = plane.delete_tenant("admin", tenant_id, tenant_id)
        assert deleted["deleted_events"] == 1
        with pytest.raises(NotFoundError):
            plane.tenant_snapshot("admin", tenant_id)
        audit = plane.audit_global("admin", tenant_id=tenant_id)["entries"]
        assert any(entry["action"] == "tenant.delete" for entry in audit)
    finally:
        plane.close()


def test_project_delete_keeps_other_project_events() -> None:
    plane = _plane()
    try:
        tenant_id, tenant_token = _tenant(plane)
        first_id, first_key = _project(plane, tenant_id, tenant_token)
        second = plane.create_project(tenant_token, tenant_id, "api")
        second_id = str(second["project"]["id"])
        second_key = str(second["api_key"])
        plane.ingest(first_key, {"event_id": "first-1", "type": "error"})
        plane.ingest(second_key, {"event_id": "second-1", "type": "error"})
        deleted = plane.delete_project(tenant_token, tenant_id, first_id)
        assert deleted["deleted_events"] == 1
        events = plane.query_events(tenant_token, tenant_id)["events"]
        assert [event["project_id"] for event in events] == [second_id]
        assert plane.tenant_snapshot(tenant_token, tenant_id)["event_count"] == 1
    finally:
        plane.close()


def test_retention_purge_uses_plan_retention() -> None:
    now = [CLOCK]
    plane = _plane(clock=lambda: now[0])
    try:
        tenant_id, tenant_token = _tenant(plane, plan="free")
        _project_id, project_key = _project(plane, tenant_id, tenant_token)
        plane.ingest(project_key, {"event_id": "old", "type": "error"})
        now[0] = CLOCK + 8 * 86400
        result = plane.purge_expired("admin")
        assert result["deleted_events"] == 1
        assert plane.tenant_snapshot(tenant_token, tenant_id)["event_count"] == 0
    finally:
        plane.close()


def test_tenant_status_survives_restart(tmp_path: Any) -> None:
    path = tmp_path / "cloud.db"
    plane = _plane(path)
    tenant_id, tenant_token = _tenant(plane)
    _project_id, project_key = _project(plane, tenant_id, tenant_token)
    plane.set_tenant_status("admin", tenant_id, "suspended")
    plane.close()

    reopened = _plane(path)
    try:
        snapshot = reopened.tenant_snapshot("admin", tenant_id)
        assert snapshot["tenant"]["status"] == "suspended"
        with pytest.raises(AuthorizationError):
            reopened.ingest(project_key, {"event_id": "blocked"})
    finally:
        reopened.close()


def test_rate_limiter_blocks_and_recovers() -> None:
    now = [CLOCK]
    plane = _plane(clock=lambda: now[0], rate_limit_per_second=1)
    try:
        tenant_id, tenant_token = _tenant(plane)
        _project_id, project_key = _project(plane, tenant_id, tenant_token)
        plane.ingest(project_key, {"event_id": "rate-1"})
        with pytest.raises(RateLimitedError):
            plane.ingest(project_key, {"event_id": "rate-2"})
        now[0] = CLOCK + 2
        assert plane.ingest(project_key, {"event_id": "rate-3"})["accepted"] is True
    finally:
        plane.close()


def test_rate_limiter_unit() -> None:
    now = [CLOCK]
    limiter = RateLimiter(2, burst=2, clock=lambda: now[0])
    assert limiter.allow("a") is True
    assert limiter.allow("a") is True
    assert limiter.allow("a") is False
    now[0] = CLOCK + 0.5
    assert limiter.allow("a") is True
    assert limiter.allow("b") is True


def test_audit_log_has_actions_without_secrets() -> None:
    plane = _plane()
    try:
        tenant_id, tenant_token = _tenant(plane)
        _project_id, _project_key = _project(plane, tenant_id, tenant_token)
        plane.set_tenant_status("admin", tenant_id, "suspended")
        entries = plane.audit("admin", tenant_id, limit=50)["entries"]
        actions = {entry["action"] for entry in entries}
        assert {"tenant.create", "project.create", "tenant.status"} <= actions
        serialized = json.dumps(entries, sort_keys=True)
        assert tenant_token not in serialized
        assert "bra_sa_" not in serialized
    finally:
        plane.close()


def test_http_stage5_routes_and_request_id() -> None:
    plane = _plane()
    server = CloudServer(plane).start()
    try:
        status, health, headers = _call(server, "GET", "/ready")
        assert status == 200 and health["ready"] is True
        assert headers.get("X-Request-ID")
        status, created, _headers = _call(
            server,
            "POST",
            "/api/v1/tenants",
            {"name": "Acme", "region": "us", "plan": "team"},
            "admin",
            admin=True,
        )
        assert status == 201
        tenant_id = str(created["tenant"]["id"])
        tenant_token = str(created["admin_token"])
        status, project, _headers = _call(
            server,
            "POST",
            f"/api/v1/tenants/{tenant_id}/projects",
            {"name": "web"},
            tenant_token,
            admin=True,
        )
        assert status == 201
        project_id = str(project["project"]["id"])
        project_key = str(project["api_key"])
        status, ingested, _headers = _call(
            server,
            "POST",
            f"/api/v1/ingest/{project_id}/events",
            {"event_id": "http-1", "type": "error"},
            project_key,
        )
        assert status == 202 and ingested["duplicate"] is False
        status, audit, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}/audit",
            token=tenant_token,
            admin=True,
        )
        assert status == 200 and any(
            entry["action"] == "tenant.create" for entry in audit["entries"]
        )
        status, global_audit, _headers = _call(
            server,
            "GET",
            f"/api/v1/audit?tenant={tenant_id}",
            token="admin",
            admin=True,
        )
        assert status == 200 and any(
            entry["action"] == "tenant.create" for entry in global_audit["entries"]
        )
        status, exported, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}/export",
            token=tenant_token,
            admin=True,
        )
        assert status == 200 and exported["tenant"]["id"] == tenant_id
        assert len(exported["events"]) == 1
        status, _purged, _headers = _call(
            server,
            "POST",
            "/api/v1/maintenance/purge",
            token="admin",
            admin=True,
        )
        assert status == 200
        assert _call(server, "GET", f"/api/v1/tenants/{tenant_id}/usage")[0] == 400
        assert _call(server, "POST", "/api/v1/payments/webhook", {})[0] == 400
        status, deleted, _headers = _call(
            server,
            "DELETE",
            f"/api/v1/tenants/{tenant_id}/projects/{project_id}",
            token=tenant_token,
            admin=True,
        )
        assert status == 200 and deleted["deleted_events"] == 1
        status, deleted_tenant, _headers = _call(
            server,
            "DELETE",
            f"/api/v1/tenants/{tenant_id}",
            {"confirm": tenant_id},
            "admin",
            admin=True,
        )
        assert status == 200 and deleted_tenant["tenant_id"] == tenant_id
    finally:
        server.close()


def test_region_data_zone_and_plan_retention() -> None:
    assert get_region("eu").data_zone == "eu"
    assert get_region("eu").retention_days == 30
    assert plan_for("free").retention_days == 7
    assert plan_for("team").retention_days == 30
    assert plan_for("enterprise").retention_days == 90


def test_billing_and_payment_modules_are_removed() -> None:
    import importlib.util

    import strelton.cloud as cloud

    assert importlib.util.find_spec("strelton.cloud.billing") is None
    assert importlib.util.find_spec("strelton.cloud.payments") is None
    assert not hasattr(cloud, "BillingLedger")
    assert not hasattr(cloud, "UsageDecision")
    assert not hasattr(cloud, "sign_payload")
    assert not hasattr(cloud, "parse_payment_event")
