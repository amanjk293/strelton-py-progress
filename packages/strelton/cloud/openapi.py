from __future__ import annotations

from typing import Any


def _json_body(schema: dict[str, Any]) -> dict[str, Any]:
    return {
        "required": True,
        "content": {"application/json": {"schema": schema}},
    }


def _response(description: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {"description": description}
    if schema is not None:
        value["content"] = {"application/json": {"schema": schema}}
    return value


def _bearer() -> list[dict[str, Any]]:
    return [{"bearerAuth": []}]


def openapi_document() -> dict[str, Any]:
    object_schema = {"type": "object", "additionalProperties": True}
    error_schema = {
        "type": "object",
        "required": ["ok", "code", "message"],
        "properties": {
            "ok": {"type": "boolean"},
            "code": {"type": "string"},
            "message": {"type": "string"},
        },
    }
    document: dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {
            "title": "Strelton Cloud API",
            "version": "1.0.0",
            "description": "Tenant, project, ingest, audit and lifecycle API.",
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"},
                "adminToken": {"type": "apiKey", "in": "header", "name": "X-Strelton-Admin"},
                "ingestKey": {"type": "apiKey", "in": "header", "name": "X-Strelton-Key"},
            },
            "schemas": {
                "Error": error_schema,
                "Event": {
                    "type": "object",
                    "required": ["event_id"],
                    "properties": {
                        "event_id": {"type": "string"},
                        "type": {"type": "string"},
                    },
                    "additionalProperties": True,
                },
            },
            "responses": {
                "Unauthorized": {
                    "description": "Missing or invalid credential",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
                "Forbidden": {
                    "description": "Credential does not own the resource",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
                "NotFound": {
                    "description": "Resource not found",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
                "PayloadTooLarge": {
                    "description": "Request body exceeds the configured limit",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
            },
        },
        "paths": {
            "/health": {
                "get": {
                    "operationId": "health",
                    "summary": "Read service health",
                    "responses": {"200": _response("Health snapshot", object_schema)},
                }
            },
            "/ready": {
                "get": {
                    "operationId": "ready",
                    "summary": "Read readiness",
                    "responses": {"200": _response("Readiness snapshot", object_schema)},
                }
            },
            "/api/v1/openapi.json": {
                "get": {
                    "operationId": "openapi",
                    "summary": "Read this OpenAPI document",
                    "responses": {"200": _response("OpenAPI document", object_schema)},
                }
            },
            "/api/v1/regions": {
                "get": {
                    "operationId": "listRegions",
                    "summary": "List regions",
                    "responses": {"200": _response("Regions", object_schema)},
                }
            },
            "/api/v1/plans": {
                "get": {
                    "operationId": "listPlans",
                    "summary": "List plans",
                    "responses": {"200": _response("Plans", object_schema)},
                }
            },
            "/api/v1/audit": {
                "get": {
                    "operationId": "auditGlobal",
                    "summary": "Read audit entries",
                    "security": _bearer(),
                    "parameters": [
                        {"name": "tenant", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer"}},
                    ],
                    "responses": {
                        "200": _response("Audit entries", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                    },
                }
            },
            "/api/v1/tenants": {
                "post": {
                    "operationId": "createTenant",
                    "summary": "Create a tenant",
                    "security": _bearer(),
                    "requestBody": _json_body(
                        {
                            "type": "object",
                            "required": ["name"],
                            "properties": {
                                "name": {"type": "string"},
                                "region": {"type": "string"},
                                "plan": {"type": "string"},
                            },
                        }
                    ),
                    "responses": {
                        "201": _response("Tenant created", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                    },
                }
            },
            "/api/v1/tenants/{tenant}": {
                "get": {
                    "operationId": "getTenant",
                    "summary": "Read a tenant snapshot",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {
                        "200": _response("Tenant snapshot", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                        "403": {"$ref": "#/components/responses/Forbidden"},
                        "404": {"$ref": "#/components/responses/NotFound"},
                    },
                },
                "delete": {
                    "operationId": "deleteTenant",
                    "summary": "Delete a tenant with exact confirmation",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {
                            "name": "confirm",
                            "in": "query",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                    ],
                    "responses": {
                        "200": _response("Tenant deleted", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                        "403": {"$ref": "#/components/responses/Forbidden"},
                        "404": {"$ref": "#/components/responses/NotFound"},
                    },
                },
            },
            "/api/v1/tenants/{tenant}/projects": {
                "get": {
                    "operationId": "listProjects",
                    "summary": "List tenant projects",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {"200": _response("Projects", object_schema)},
                },
                "post": {
                    "operationId": "createProject",
                    "summary": "Create a project and ingest key",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "requestBody": _json_body(
                        {
                            "type": "object",
                            "required": ["name"],
                            "properties": {"name": {"type": "string"}},
                        }
                    ),
                    "responses": {"201": _response("Project created", object_schema)},
                },
            },
            "/api/v1/ingest/{project}/envelope": {
                "post": {
                    "operationId": "ingestEnvelope",
                    "summary": "Ingest one envelope or event",
                    "security": [{"ingestKey": []}],
                    "parameters": [
                        {
                            "name": "project",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {"name": "region", "in": "query", "schema": {"type": "string"}},
                    ],
                    "requestBody": _json_body({"$ref": "#/components/schemas/Event"}),
                    "responses": {
                        "202": _response("Accepted", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                        "403": {"$ref": "#/components/responses/Forbidden"},
                        "413": {"$ref": "#/components/responses/PayloadTooLarge"},
                    },
                }
            },
            "/api/v1/ingest/{project}/events": {
                "post": {
                    "operationId": "ingestEvent",
                    "summary": "Ingest one event",
                    "security": [{"ingestKey": []}],
                    "parameters": [
                        {
                            "name": "project",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {"name": "region", "in": "query", "schema": {"type": "string"}},
                    ],
                    "requestBody": _json_body({"$ref": "#/components/schemas/Event"}),
                    "responses": {
                        "202": _response("Accepted", object_schema),
                        "401": {"$ref": "#/components/responses/Unauthorized"},
                        "403": {"$ref": "#/components/responses/Forbidden"},
                        "413": {"$ref": "#/components/responses/PayloadTooLarge"},
                    },
                }
            },
            "/api/v1/tenants/{tenant}/events": {
                "get": {
                    "operationId": "queryEvents",
                    "summary": "Query tenant events",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {"name": "project", "in": "query", "schema": {"type": "string"}},
                        {"name": "limit", "in": "query", "schema": {"type": "integer"}},
                    ],
                    "responses": {"200": _response("Events", object_schema)},
                }
            },
            "/api/v1/maintenance/purge": {
                "post": {
                    "operationId": "purgeExpired",
                    "summary": "Purge expired events",
                    "security": _bearer(),
                    "responses": {"200": _response("Purge result", object_schema)},
                }
            },
        },
    }
    document["paths"].update(
        {
            "/api/v1/tenants/{tenant}": {
                "patch": {
                    "operationId": "setTenantStatus",
                    "summary": "Set tenant active, suspended or closed",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "requestBody": _json_body(
                        {
                            "type": "object",
                            "required": ["status"],
                            "properties": {"status": {"type": "string"}},
                        }
                    ),
                    "responses": {"200": _response("Tenant status", object_schema)},
                }
            },
            "/api/v1/tenants/{tenant}/projects/{project}": {
                "patch": {
                    "operationId": "setProjectActive",
                    "summary": "Pause or resume a project",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {
                            "name": "project",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                    ],
                    "requestBody": _json_body(
                        {
                            "type": "object",
                            "required": ["active"],
                            "properties": {"active": {"type": "boolean"}},
                        }
                    ),
                    "responses": {"200": _response("Project state", object_schema)},
                },
                "delete": {
                    "operationId": "deleteProject",
                    "summary": "Delete a project and its events",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {
                            "name": "project",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                    ],
                    "responses": {"200": _response("Project deleted", object_schema)},
                },
            },
            "/api/v1/tenants/{tenant}/audit": {
                "get": {
                    "operationId": "readTenantAudit",
                    "summary": "Read tenant audit entries",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {"name": "limit", "in": "query", "schema": {"type": "integer"}},
                    ],
                    "responses": {"200": _response("Audit entries", object_schema)},
                }
            },
            "/api/v1/tenants/{tenant}/export": {
                "get": {
                    "operationId": "exportTenant",
                    "summary": "Export all tenant data",
                    "security": _bearer(),
                    "parameters": [
                        {
                            "name": "tenant",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                        }
                    ],
                    "responses": {"200": _response("Tenant export", object_schema)},
                }
            },
        }
    )
    return document


__all__ = ["openapi_document"]
