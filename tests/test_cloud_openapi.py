from __future__ import annotations

import json
import urllib.request

from strelton.cloud import CloudServer, openapi_document


def test_openapi_document_covers_ingest_and_auth() -> None:
    document = openapi_document()
    assert document["openapi"] == "3.1.0"
    assert "/api/v1/ingest/{project}/envelope" in document["paths"]
    assert "ingestKey" in document["components"]["securitySchemes"]


def test_openapi_operations_have_responses() -> None:
    document = openapi_document()
    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            assert method in {"get", "post", "patch", "delete"}, (path, method)
            assert operation["responses"], (path, method)
            assert operation["operationId"], (path, method)


def test_cloud_server_serves_openapi() -> None:
    server = CloudServer().start()
    try:
        with urllib.request.urlopen(f"{server.url}/api/v1/openapi.json", timeout=5) as response:
            assert response.status == 200
            document = json.loads(response.read())
    finally:
        server.close()
    assert document["info"]["title"] == "Strelton Cloud API"
    assert "/api/v1/tenants/{tenant}/usage" not in document["paths"]
    assert "/api/v1/payments/webhook" not in document["paths"]
    assert "/api/v1/tenants/{tenant}/events" in document["paths"]
