# Stage 4 report — Strelton Cloud control plane

> Historical report. Billing, usage metering, invoices and quotas were removed
> by ADR `0099-remove-cloud-billing-payments.md`; `strelton.cloud.billing` no
> longer exists. The control plane now keeps regions, tenancy, ingest, audit
> and retention tiers only.

Stage 4 was not defined in the repository or in `improvements.txt`. Section 21
of the spec describes the hosted product as Stage 3 of the backend roadmap,
while the repository audit used Stage 3 for delivery and proof. R-12 requires a
decision and an ADR, so Stage 4 is the cloud control plane described by ADR
`0097-stage4-cloud-control-plane.md`.

## Scope

Stage 4 implements the control-plane pieces that can be proved inside this
repository without external infrastructure:

- US and EU regions with separate ingest hosts, data zones, currencies and
  retention defaults.
- Tenant creation, tenant admin tokens and project ingest keys.
- Region pinning and rejection of cross-region ingest.
- Tenant-scoped event storage and queries.
- Idempotent ingest by event ID.
- Usage metering by tenant, period, project and category.
- `free`, `team` and `enterprise` plans with included events, overage pricing,
  hard caps and `Retry-After` responses.
- Invoice generation with region currency.
- A standard-library HTTP API and `strelton cloud serve` CLI.

## Packages and files

| File | Purpose |
|---|---|
| `packages/strelton/cloud/regions.py` | Region catalog, aliases and ingest-host lookup |
| `packages/strelton/cloud/tenancy.py` | Tenants, projects, hashed admin tokens and ingest keys |
| `packages/strelton/cloud/billing.py` | Plans, usage ledger, hard caps and invoices |
| `packages/strelton/cloud/storage.py` | Tenant-scoped SQLite event store with idempotency |
| `packages/strelton/cloud/control.py` | Authorisation, ingest, queries, usage and invoices |
| `packages/strelton/cloud/api.py` | Standard-library HTTP server |
| `packages/strelton/cloud/errors.py` | Typed HTTP errors |
| `tests/test_cloud_stage4.py` | Region, tenancy, billing, storage, concurrency and HTTP tests |

## Security invariants

- A tenant admin token can only read or administer its own tenant. A cross-tenant
  request returns `403`.
- A project ingest key can only ingest. It cannot query events, read usage or
  create projects.
- The project ID in an ingest path must match the project that owns the key.
- Every event query is scoped by `tenant_id`; a project from another tenant is
  rejected.
- Only SHA-256 hashes of admin tokens and ingest keys are stored. Snapshots
  expose prefixes, never hashes or raw keys.
- A suspended tenant or paused project stops accepting events.
- A tenant pinned to `eu` cannot ingest through `us`, and the reverse.

## Billing invariants

- Duplicate event IDs are accepted idempotently and billed once.
- Usage is counted per tenant, period, project and category.
- A free tenant is capped at 50,000 events. The next event returns
  `429 quota_exceeded` with `Retry-After: 3600`.
- Team overage is 25 cents per 1,000 events. Enterprise overage is 10 cents per
  1,000 events and has no hard cap.
- Invoices use USD for `us` and EUR for `eu`.

## HTTP API

`GET /health`, `GET /api/v1/regions` and `GET /api/v1/plans` are public.
Tenant creation requires a global admin token. Project creation, event queries,
usage and invoices require a tenant admin token. Ingest requires a project key.
The complete route table is in `docs/cloud/README.md`.

## Verification

```text
PYTHONPATH=packages .venv-stage1/bin/python -m pytest -q tests/test_cloud_stage4.py
16 passed

uvx ruff check packages/strelton/cloud tests/test_cloud_stage4.py
All checks passed!

uvx mypy packages/strelton/cloud
Success: no issues found in 8 source files

python3 tools/conformance.py packages/strelton/cloud
conformance: 8 files, 0 problems

PYTHONPATH=packages .venv-stage1/bin/python -m pytest -q
304 passed, 36 skipped
```

## Deliberate exclusions

Stage 5 (`STAGE5_REPORT.md`) removes the metadata-persistence and payment
limitations below; this list records what Stage 4 itself did not include.

- No Kafka, ClickHouse, Postgres, Kubernetes or multi-node deployment. The
  SQLite store and in-process registry are reference implementations.
- No payment processor. Invoices are generated; charging is an integration.
- No SOC 2, ISO 27001, HIPAA, status page or subprocessor operations. Those are
  company processes, not SDK code.
- Tenant and project metadata is in memory. Production persistence is a
  deployment concern and is called out in the docs.
