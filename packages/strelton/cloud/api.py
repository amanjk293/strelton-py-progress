from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional, cast
from urllib.parse import parse_qs, urlparse

from .control import CloudControlPlane
from .errors import CloudError, PayloadTooLargeError
from .plans import PLANS
from .regions import all_regions


class _CloudHTTPServer(ThreadingHTTPServer):
    control: CloudControlPlane
    max_body: int


class CloudServer:
    def __init__(
        self,
        control: Optional[CloudControlPlane] = None,
        host: str = "127.0.0.1",
        port: int = 0,
        *,
        max_body: int = 1024 * 1024,
    ) -> None:
        self.control = control or CloudControlPlane()
        self.max_body = max_body
        self.httpd = _CloudHTTPServer((host, port), _Handler)
        self.httpd.control = self.control
        self.httpd.max_body = max_body
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def url(self) -> str:
        host = str(self.httpd.server_address[0])
        if ":" in host:
            host = f"[{host}]"
        return f"http://{host}:{self.port}"

    def start(self) -> CloudServer:
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def close(self) -> None:
        self.stop()
        self.control.close()


class _Handler(BaseHTTPRequestHandler):
    server_version = "StreltonCloud/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _server(self) -> _CloudHTTPServer:
        return cast(_CloudHTTPServer, self.server)

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        *,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        request_id = getattr(self, "_request_id", "")
        if request_id:
            self.send_header("X-Request-ID", request_id)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _token(self) -> str:
        token = self.headers.get("X-Strelton-Admin", "")
        if token:
            return token
        token = self.headers.get("X-Strelton-Key", "")
        if token:
            return token
        authorization = self.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            return authorization[7:].strip()
        return ""

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > self._server().max_body:
            raise PayloadTooLargeError("request body is too large")
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CloudError("invalid JSON body") from exc
        if not isinstance(value, dict):
            raise CloudError("JSON body must be an object")
        return value

    def do_GET(self) -> None:
        self._run(self._get)

    def do_POST(self) -> None:
        self._run(self._post)

    def do_PATCH(self) -> None:
        self._run(self._patch)

    def do_DELETE(self) -> None:
        self._run(self._delete)

    def _run(self, handler: Any) -> None:
        supplied = self.headers.get("X-Request-ID", "")
        self._request_id = (
            supplied
            if supplied
            and len(supplied) <= 128
            and all(
                char.isascii() and (char.isalnum() or char in "-_.")
                for char in supplied
            )
            else uuid.uuid4().hex
        )
        try:
            handler()
        except CloudError as exc:
            headers = (
                {"Retry-After": str(exc.retry_after)}
                if exc.retry_after is not None
                else None
            )
            self._send_json(exc.status, exc.to_dict(), headers=headers)
        except ValueError as exc:
            self._send_json(400, {"ok": False, "code": "bad_request", "message": str(exc)})
        except Exception:
            self._send_json(
                500,
                {
                    "ok": False,
                    "code": "internal_error",
                    "message": "internal server error",
                },
            )

    def _parts(self) -> tuple[list[str], dict[str, list[str]]]:
        parsed = urlparse(self.path)
        parts = [part for part in parsed.path.split("/") if part]
        return parts, parse_qs(parsed.query)

    def _get(self) -> None:
        parts, query = self._parts()
        token = self._token()
        if parts in (["health"], ["ready"]):
            self._send_json(200, self._server().control.health())
            return
        if parts == ["api", "v1", "openapi.json"]:
            from .openapi import openapi_document

            self._send_json(200, openapi_document())
            return
        if parts == ["api", "v1", "regions"]:
            self._send_json(
                200,
                {"ok": True, "regions": [region.to_dict() for region in all_regions()]},
            )
            return
        if parts == ["api", "v1", "plans"]:
            self._send_json(
                200,
                {"ok": True, "plans": {name: plan.to_dict() for name, plan in PLANS.items()}},
            )
            return
        if parts == ["api", "v1", "audit"]:
            tenant_id = query.get("tenant", [None])[0]
            limit = int(query.get("limit", ["100"])[0])
            self._send_json(
                200,
                self._server().control.audit_global(
                    token, tenant_id=tenant_id, limit=limit
                ),
            )
            return
        if len(parts) >= 3 and parts[:2] == ["api", "v1"] and parts[2] == "tenants":
            self._get_tenant(parts, query, token)
            return
        raise CloudError("route not found")

    def _get_tenant(
        self,
        parts: list[str],
        query: dict[str, list[str]],
        token: str,
    ) -> None:
        if len(parts) < 4:
            raise CloudError("tenant id is required")
        tenant_id = parts[3]
        control = self._server().control
        if len(parts) == 4:
            self._send_json(200, control.tenant_snapshot(token, tenant_id))
            return
        resource = parts[4]
        if resource == "projects":
            self._send_json(200, control.list_projects(token, tenant_id))
            return
        if resource == "events":
            project_id = query.get("project", [None])[0]
            limit = int(query.get("limit", ["100"])[0])
            self._send_json(
                200,
                control.query_events(
                    token,
                    tenant_id,
                    project_id=project_id,
                    limit=limit,
                ),
            )
            return
        if resource == "audit":
            limit = int(query.get("limit", ["100"])[0])
            self._send_json(200, control.audit(token, tenant_id, limit))
            return
        if resource == "export":
            self._send_json(200, control.export_tenant(token, tenant_id))
            return
        raise CloudError("route not found")

    def _post(self) -> None:
        parts, query = self._parts()
        token = self._token()
        control = self._server().control
        if parts == ["api", "v1", "maintenance", "purge"]:
            self._send_json(200, control.purge_expired(token))
            return
        if parts == ["api", "v1", "tenants"]:
            body = self._read_json()
            name = str(body.get("name", ""))
            region = str(body.get("region", "us"))
            plan = str(body.get("plan", "free"))
            self._send_json(
                201,
                control.create_tenant(token, name, region, plan),
            )
            return
        if len(parts) == 5 and parts[:3] == ["api", "v1", "tenants"] and parts[4] == "projects":
            body = self._read_json()
            self._send_json(
                201,
                control.create_project(token, parts[3], str(body.get("name", ""))),
            )
            return
        if (
            len(parts) == 5
            and parts[:3] == ["api", "v1", "ingest"]
            and parts[4] in {"envelope", "events"}
        ):
            body = self._read_json()
            region = query.get("region", [self.headers.get("X-Strelton-Region", "")])[0]
            self._send_json(
                202,
                control.ingest(
                    token,
                    body,
                    region=region or None,
                    project_id=parts[3],
                ),
            )
            return
        raise CloudError("route not found")

    def _patch(self) -> None:
        parts, _query = self._parts()
        token = self._token()
        control = self._server().control
        if len(parts) == 4 and parts[:3] == ["api", "v1", "tenants"]:
            body = self._read_json()
            self._send_json(
                200,
                control.set_tenant_status(token, parts[3], str(body.get("status", ""))),
            )
            return
        if (
            len(parts) == 6
            and parts[:3] == ["api", "v1", "tenants"]
            and parts[4] == "projects"
        ):
            body = self._read_json()
            self._send_json(
                200,
                control.set_project_active(
                    token,
                    parts[3],
                    parts[5],
                    bool(body.get("active", True)),
                ),
            )
            return
        raise CloudError("route not found")

    def _delete(self) -> None:
        parts, _query = self._parts()
        token = self._token()
        control = self._server().control
        if len(parts) == 4 and parts[:3] == ["api", "v1", "tenants"]:
            body = self._read_json()
            self._send_json(
                200,
                control.delete_tenant(
                    token, parts[3], str(body.get("confirm", ""))
                ),
            )
            return
        if (
            len(parts) == 6
            and parts[:3] == ["api", "v1", "tenants"]
            and parts[4] == "projects"
        ):
            self._send_json(200, control.delete_project(token, parts[3], parts[5]))
            return
        raise CloudError("route not found")


__all__ = ["CloudServer"]
