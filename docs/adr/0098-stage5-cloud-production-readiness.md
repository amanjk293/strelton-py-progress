# 0098 — Stage 5 cloud production readiness

> Superseded in part by ADR `0099-remove-cloud-billing-payments.md`. Billing,
> invoices and payment webhooks described below were removed; persistence,
> audit, export, deletion, retention purge, rate limiting and deployment remain.

## Context

Stage 4 delivered the cloud control plane, but tenant metadata and usage lived
in memory, invoices were not persisted, there was no audit trail or data
lifecycle, payment was not integrated, and there were no deployment artifacts.
Those gaps were explicitly listed as Stage 4 exclusions.

## Decision

Stage 5 is cloud production readiness:

- Persist tenants, projects, usage counters, invoices, payments and audit
  entries in the same SQLite file as events. Rehydrate the registry and billing
  ledger on startup.
- Record admin actions in an audit log without raw tokens or ingest keys.
- Add tenant export, exact-confirmation tenant deletion, project deletion and
  plan-based retention purge.
- Add signed payment webhooks using HMAC-SHA256 over canonical JSON, persisted
  invoice status and idempotent payment references.
- Add an optional per-project token-bucket rate limiter.
- Add a container image, Compose file, Kubernetes manifests, health/readiness
  probes and a load/restart proof.
- Add Stage 5 CI for tests, the load proof, manifest parsing and container
  readiness.

## Consequences

- A restart preserves tenant access, project keys, usage and paid invoices.
- The reference deployment remains single-node SQLite. Horizontal scaling still
  requires Postgres and ClickHouse.
- The payment endpoint is a generic signed event, not a provider-specific
  integration.
- TLS, WAF, DNS, backups, monitoring and compliance audits remain hosting or
  company responsibilities.
