# 0097 — Stage 4 cloud control plane

> Superseded in part by ADR `0099-remove-cloud-billing-payments.md`. Billing,
> quotas, overage pricing and invoices described below were removed; regions,
> tenancy, ingest, audit and retention tiers remain.

## Context

The repository had completed Stage 1 correctness, Stage 2 zero-configuration
and verification, and Stage 3 delivery and proof. `improvements.txt` Section 21
describes a hosted product with US and EU regions, tenant isolation, billing
and quotas. No Stage 4 was defined in the repository. R-12 requires a decision
and an ADR instead of waiting for an undefined roadmap point.

## Decision

Stage 4 is the Strelton Cloud control plane. It ships in `strelton.cloud` as a
standard-library library and HTTP server:

- Regions are `us` and `eu`, with separate ingest hosts, data zones, currencies
  and retention defaults.
- A tenant is pinned to one region. Cross-region ingest is rejected.
- Tenant admin tokens are scoped to one tenant. Project ingest keys are scoped
  to one project and cannot query or administer.
- Only token and key hashes are stored. Snapshots expose prefixes only.
- Plans are `free`, `team` and `enterprise`. Usage is recorded per tenant,
  period, project and category. Hard caps return `429` with `Retry-After`.
- SQLite is the reference event store. The HTTP API is the reference control
  plane. `strelton cloud serve` starts it locally.

## Consequences

- The control plane proves region pinning, tenant isolation, idempotent ingest
  and invoice arithmetic without adding a runtime dependency.
- Tenant and project metadata is in memory in this reference implementation.
  A production deployment must persist it.
- Billing produces invoices; it does not charge payment instruments.
- Postgres, ClickHouse, Kafka, SOC 2, ISO 27001 and HIPAA remain deployment and
  company work, not SDK code.
