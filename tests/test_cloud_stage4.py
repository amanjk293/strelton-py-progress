from __future__ import annotations

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

import pytest

from strelton.cli import main
from strelton.cloud import (
    AuthenticationError,
    AuthorizationError,
    CloudControlPlane,
    CloudEventStore,
    CloudServer,
    RegionMismatchError,
    UnknownRegionError,
    UnsupportedPlanError,
    all_regions,
    get_region,
    normalize_region,
    region_from_host,
)

CLOCK = 1_700_000_000.0


def _plane() -> CloudControlPlane:
    return CloudControlPlane(admin_token="admin", clock=lambda: CLOCK)


def _tenant(
    plane: CloudControlPlane,
    name: str = "Acme",
    region: str = "us",
    plan: str = "free",
) -> tuple[str, str]:
    result = plane.create_tenant("admin", name, region, plan)
    return str(result["tenant"]["id"]), str(result["admin_token"])


def _project(
    plane: CloudControlPlane,
    tenant_id: str,
    token: str,
    name: str = "web",
) -> tuple[str, str]:
    result = plane.create_project(token, tenant_id, name)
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


def test_region_catalog_and_aliases() -> None:
    assert normalize_region("EU-West") == "eu"
    assert get_region("us-east-1").code == "us"
    assert region_from_host("ingest.eu.strelton.io").code == "eu"
    assert [region.code for region in all_regions()] == ["eu", "us"]
    with pytest.raises(UnknownRegionError):
        normalize_region("mars")


def test_tenant_and_project_keys_are_hashed_and_prefixed() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane)
    project_id, project_key = _project(plane, tenant_id, tenant_token)
    assert tenant_token.startswith("bra_sa_")
    assert project_key.startswith("bra_pub_")
    snapshot = plane.tenant_snapshot(tenant_token, tenant_id)
    tenant = snapshot["tenant"]
    assert isinstance(tenant, dict)
    assert "admin_hash" not in tenant
    projects = snapshot["projects"]
    assert isinstance(projects, list)
    assert projects[0]["id"] == project_id
    assert "key_hash" not in projects[0]
    assert plane.project_for_key(project_key) is not None


def test_tenant_admin_cannot_access_another_tenant() -> None:
    plane = _plane()
    first_id, first_token = _tenant(plane, "First")
    second_id, _second_token = _tenant(plane, "Second")
    with pytest.raises(AuthorizationError):
        plane.tenant_snapshot(first_token, second_id)
    assert plane.tenant_snapshot("admin", second_id)["tenant"]["id"] == second_id
    assert plane.tenant_snapshot("admin", first_id)["tenant"]["id"] == first_id


def test_project_key_cannot_query_or_administer() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane)
    _project_id, project_key = _project(plane, tenant_id, tenant_token)
    with pytest.raises(AuthenticationError):
        plane.query_events(project_key, tenant_id)
    with pytest.raises(AuthenticationError):
        plane.create_project(project_key, tenant_id, "other")


def test_ingest_is_idempotent_and_records_once() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane)
    project_id, project_key = _project(plane, tenant_id, tenant_token)
    first = plane.ingest(project_key, {"event_id": "evt-1", "type": "error"})
    second = plane.ingest(project_key, {"event_id": "evt-1", "type": "error"})
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert plane.query_events(tenant_token, tenant_id)["events"][0]["event_id"] == "evt-1"
    assert plane.tenant_snapshot(tenant_token, tenant_id)["event_count"] == 1
    assert plane.query_events(tenant_token, tenant_id, project_id=project_id)["events"]


def test_ingest_key_must_match_project_path() -> None:
    plane = _plane()
    first_id, first_token = _tenant(plane, "First")
    second_id, second_token = _tenant(plane, "Second")
    _first_project, first_key = _project(plane, first_id, first_token)
    second_project, _second_key = _project(plane, second_id, second_token)
    with pytest.raises(AuthorizationError):
        plane.ingest(first_key, {"event_id": "cross"}, project_id=second_project)


def test_region_is_pinned_to_tenant() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane, "Euro", region="eu", plan="team")
    _project_id, project_key = _project(plane, tenant_id, tenant_token)
    assert plane.ingest(project_key, {"event_id": "eu-1"})["region"] == "eu"
    assert plane.ingest(project_key, {"event_id": "eu-2"}, region="eu-west")["region"] == "eu"
    with pytest.raises(RegionMismatchError):
        plane.ingest(project_key, {"event_id": "eu-3"}, region="us")


def test_unknown_plan_and_missing_tenant() -> None:
    plane = _plane()
    with pytest.raises(UnsupportedPlanError):
        plane.create_tenant("admin", "Acme", "us", "platinum")
    with pytest.raises(AuthenticationError):
        plane.create_tenant("wrong", "Acme", "us", "free")


def test_project_pause_and_tenant_suspend_block_ingest() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane)
    project_id, project_key = _project(plane, tenant_id, tenant_token)
    plane.set_project_active(tenant_token, tenant_id, project_id, False)
    with pytest.raises(AuthenticationError):
        plane.ingest(project_key, {"event_id": "paused"})
    plane.set_project_active(tenant_token, tenant_id, project_id, True)
    plane.set_tenant_status("admin", tenant_id, "suspended")
    with pytest.raises(AuthorizationError):
        plane.ingest(project_key, {"event_id": "suspended"})


def test_concurrent_ingest_keeps_exact_events() -> None:
    plane = _plane()
    tenant_id, tenant_token = _tenant(plane, plan="team")
    _project_id, project_key = _project(plane, tenant_id, tenant_token)

    def send(index: int) -> bool:
        result = plane.ingest(
            project_key,
            {"event_id": f"concurrent-{index}", "type": "transaction"},
        )
        return bool(result["accepted"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(pool.map(send, range(400)))
    assert plane.query_events(tenant_token, tenant_id, limit=1000)["events"]
    assert plane.tenant_snapshot(tenant_token, tenant_id)["event_count"] == 400


def test_event_store_is_tenant_scoped_and_persistent(tmp_path: Any) -> None:
    path = tmp_path / "cloud.db"
    store = CloudEventStore(path)
    first, created = store.put("t1", "p1", "us", "same", {"value": 1}, received=100.0)
    assert created is True and first > 0
    _row, duplicate = store.put("t1", "p1", "us", "same", {"value": 2}, received=100.0)
    assert duplicate is False
    _row, other = store.put("t2", "p2", "eu", "same", {"value": 3}, received=100.0)
    assert other is True
    assert store.count("t1") == 1
    assert store.count("t2") == 1
    assert store.list("t1")[0]["payload"] == {"value": 1}
    assert store.purge_before("t1", 200.0) == 1
    store.close()
    reopened = CloudEventStore(path)
    assert reopened.count("t2") == 1
    reopened.close()


def test_http_tenant_lifecycle_and_isolation() -> None:
    plane = _plane()
    server = CloudServer(plane).start()
    try:
        status, health, _headers = _call(server, "GET", "/health")
        assert status == 200 and health["ok"] is True
        assert _call(server, "GET", "/api/v1/regions")[0] == 200
        assert _call(server, "GET", "/api/v1/plans")[0] == 200
        status, created, _headers = _call(
            server,
            "POST",
            "/api/v1/tenants",
            {"name": "Acme", "region": "eu", "plan": "team"},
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
            f"/api/v1/ingest/{project_id}/envelope?region=eu",
            {"event_id": "http-1", "type": "error", "message": "boom"},
            project_key,
        )
        assert status == 202 and ingested["duplicate"] is False
        status, duplicate, _headers = _call(
            server,
            "POST",
            f"/api/v1/ingest/{project_id}/events",
            {"event_id": "http-1", "type": "error", "message": "boom"},
            project_key,
            headers={"X-Strelton-Region": "eu"},
        )
        assert status == 202 and duplicate["duplicate"] is True
        status, events, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}/events",
            token=tenant_token,
            admin=True,
        )
        assert status == 200 and events["events"][0]["event_id"] == "http-1"
        status, projects, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}/projects",
            token=tenant_token,
            admin=True,
        )
        assert status == 200 and projects["projects"][0]["id"] == project_id
        _other_id, other_token = _tenant(plane, "Other")
        status, denied, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}/events",
            token=other_token,
            admin=True,
        )
        assert status == 403 and denied["code"] == "forbidden"
        assert _call(server, "GET", f"/api/v1/tenants/{tenant_id}/events")[0] == 401
        status, mismatch, _headers = _call(
            server,
            "POST",
            f"/api/v1/ingest/{project_id}/envelope",
            {"event_id": "http-2"},
            project_key,
            headers={"X-Strelton-Region": "us"},
        )
        assert status == 409 and mismatch["code"] == "region_mismatch"
        status, paused, _headers = _call(
            server,
            "PATCH",
            f"/api/v1/tenants/{tenant_id}/projects/{project_id}",
            {"active": False},
            tenant_token,
            admin=True,
        )
        assert status == 200 and paused["project"]["active"] is False
        assert _call(
            server,
            "POST",
            f"/api/v1/ingest/{project_id}/envelope",
            {"event_id": "http-3"},
            project_key,
        )[0] == 401
        status, suspended, _headers = _call(
            server,
            "PATCH",
            f"/api/v1/tenants/{tenant_id}",
            {"status": "suspended"},
            "admin",
            admin=True,
        )
        assert status == 200 and suspended["tenant"]["status"] == "suspended"
        assert _call(server, "GET", "/api/v1/unknown")[0] == 400
    finally:
        server.close()


def test_http_payload_limit_and_bearer_token() -> None:
    plane = _plane()
    server = CloudServer(plane, max_body=64).start()
    try:
        status, created, _headers = _call(
            server,
            "POST",
            "/api/v1/tenants",
            {"name": "Acme", "region": "us", "plan": "free"},
            "admin",
            admin=True,
        )
        assert status == 201
        tenant_id = str(created["tenant"]["id"])
        tenant_token = str(created["admin_token"])
        status, _payload, _headers = _call(
            server,
            "POST",
            f"/api/v1/tenants/{tenant_id}/projects",
            {"name": "web"},
            tenant_token,
            admin=True,
        )
        assert status == 201
        status, payload, _headers = _call(
            server,
            "POST",
            f"/api/v1/tenants/{tenant_id}/projects",
            {"name": "x" * 200},
            tenant_token,
            admin=True,
        )
        assert status == 413 and payload["code"] == "payload_too_large"
        status, snapshot, _headers = _call(
            server,
            "GET",
            f"/api/v1/tenants/{tenant_id}",
            headers={"Authorization": f"Bearer {tenant_token}"},
        )
        assert status == 200 and snapshot["tenant"]["id"] == tenant_id
    finally:
        server.close()


def test_cloud_cli_requires_admin_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRELTON_CLOUD_ADMIN_TOKEN", raising=False)
    assert main(["cloud", "serve"]) == 2
