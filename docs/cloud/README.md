# Strelton Cloud control plane

`strelton.cloud` is a reference control plane for the hosted product described
in Section 21 of `improvements.txt`: US and EU regions, tenant isolation, event
ingest, audit, retention and deployment. It is a library plus a
standard-library HTTP server, not a hosted service, and it does not replace the
SDK transport.

Billing and payment processing are intentionally not part of the SDK. The
earlier Stage 4/5 billing ledger, invoices and signed payment webhooks were
removed by ADR `0099-remove-cloud-billing-payments.md`.

## Run

```sh
export STRELTON_CLOUD_ADMIN_TOKEN="$(python -c 'import secrets; print("bra_sa_" + secrets.token_urlsafe(24))')"
strelton cloud serve --host 127.0.0.1 --port 8080 \
  --storage strelton-cloud.db --metadata strelton-cloud.db \
  --rate-limit 1000
```

The admin token is required. It is never printed by the server. One SQLite file
holds events, tenant/project metadata and audit entries, so a restart preserves
them. `--metadata` defaults to the `--storage` path when omitted.

## Regions

| Code | Ingest host | Data zone | Default retention |
|---|---|---|---|
| `us` | `ingest.us.strelton.io` | `us` | 30 days |
| `eu` | `ingest.eu.strelton.io` | `eu` | 30 days |

A tenant is pinned to one region at creation. An ingest request that names a
different region is rejected with `409 region_mismatch`. Aliases such as
`us-east-1`, `eu-west` and `emea` are normalised to `us` or `eu`.

## Retention tiers

| Tier | Event retention |
|---|---:|
| `free` | 7 days |
| `team` | 30 days |
| `enterprise` | 90 days |

Usage is counted only as stored events per tenant and project. There are no
event quotas, overage prices or invoices.

## Security model

- Global admin tokens are created by the operator and are required to create
  tenants.
- Each tenant gets a tenant admin token (`bra_sa_`) that can only read and
  administer that tenant.
- Each project gets an ingest key (`bra_pub_`) that can only ingest into that
  project. It cannot query events or create projects.
- Only SHA-256 hashes of admin tokens and ingest keys are stored. Snapshots
  expose prefixes, never hashes or raw keys.
- Every event query is scoped by `tenant_id`. A project path that does not
  belong to the tenant is rejected.
- Ingest path project IDs must match the project that owns the ingest key.
- Suspended tenants and paused projects stop accepting events.
- Admin actions write an audit entry with the actor, action, tenant and target.
  Audit entries never contain raw tokens or ingest keys.
- Ingest can be rate-limited per project with `--rate-limit`. A blocked request
  returns `429 rate_limited` with `Retry-After`.
- Tenants can export their data and global admin can delete a tenant and all
  of its events after an exact-id confirmation.

## HTTP API

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/health` | none | Service, regions, retention tiers and tenant count |
| `GET` | `/api/v1/regions` | none | Region catalog |
| `GET` | `/api/v1/plans` | none | Retention tier catalog |
| `GET` | `/api/v1/openapi.json` | none | OpenAPI 3.1 document |
| `POST` | `/api/v1/tenants` | global admin | Create a tenant |
| `GET` | `/api/v1/tenants/{tenant}` | tenant admin | Tenant, projects and event count |
| `PATCH` | `/api/v1/tenants/{tenant}` | global admin | Set `active`, `suspended` or `closed` |
| `POST` | `/api/v1/tenants/{tenant}/projects` | tenant admin | Create a project and ingest key |
| `GET` | `/api/v1/tenants/{tenant}/projects` | tenant admin | List projects |
| `PATCH` | `/api/v1/tenants/{tenant}/projects/{project}` | tenant admin | Pause or resume a project |
| `POST` | `/api/v1/ingest/{project}/envelope` | ingest key | Ingest one event |
| `POST` | `/api/v1/ingest/{project}/events` | ingest key | Ingest one event |
| `GET` | `/api/v1/tenants/{tenant}/events` | tenant admin | Query tenant events |
| `GET` | `/api/v1/tenants/{tenant}/audit` | tenant admin | Audit entries |
| `GET` | `/api/v1/audit?tenant=...` | global admin | Global or filtered audit entries |
| `GET` | `/api/v1/tenants/{tenant}/export` | tenant admin | Tenant data export |
| `DELETE` | `/api/v1/tenants/{tenant}` | global admin | Delete a tenant and its events |
| `DELETE` | `/api/v1/tenants/{tenant}/projects/{project}` | tenant admin | Delete a project and its events |
| `POST` | `/api/v1/maintenance/purge` | global admin | Apply tier retention |
| `GET` | `/ready` | none | Readiness probe |

Send an admin token in `X-Strelton-Admin`, an ingest key in
`X-Strelton-Key`, or either in `Authorization: Bearer ...`. The ingest region
can be sent as `?region=eu` or `X-Strelton-Region: eu`.

## Python

```python
from strelton.cloud import CloudControlPlane, CloudServer

control = CloudControlPlane(
    storage_path="strelton-cloud.db",
    metadata_path="strelton-cloud.db",
    admin_token="...",
    rate_limit_per_second=1000,
)
server = CloudServer(control, port=8080).start()
try:
    created = control.create_tenant("...", "Acme", "eu", "team")
    tenant_id = created["tenant"]["id"]
    project = control.create_project(created["admin_token"], tenant_id, "web")
    control.ingest(project["api_key"], {"event_id": "evt-1", "type": "error"})
finally:
    server.close()
```

## Deliberate limits

- SQLite is the reference event, metadata and audit store. It is single-writer
  and single-node; move to Postgres and ClickHouse before horizontal scaling.
- Billing, invoices and payment processing are not implemented. A real hosted
  service owns those concerns outside this SDK.
- The Kubernetes deployment is one replica with a `ReadWriteOnce` volume.
- TLS, WAF, DNS, backups, monitoring and SOC 2/ISO 27001/HIPAA operations belong
  to the hosting platform and company processes, not SDK code.
