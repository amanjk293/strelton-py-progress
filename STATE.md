# STATE

Last updated: 2026-12-16

Branch: `stage5-cloud`
Local detailed history: `stage1-complete`
Mission: complete all 173 items in `/workspace/stage1_attachments/improvements.txt`.

## Current wave

Stage 5 complete. See `STAGE5_REPORT.md` and ADR
`docs/adr/0098-stage5-cloud-production-readiness.md`.

- Persistent tenants, projects and audit in SQLite.
- Tenant export, exact-confirmation deletion, project deletion and retention
  purge.
- Optional per-project rate limiting and request IDs.
- Billing, invoices and payment webhooks were removed by ADR 0099; only
  retention tiers remain.
- Container, Compose and Kubernetes deployment artifacts with readiness and
  liveness probes.
- Load and restart proof in `tools/cloud_load.py` and Stage 5 CI.

## Previous wave

Stage 4 complete. See `STAGE4_REPORT.md` and ADR
`docs/adr/0097-stage4-cloud-control-plane.md`.

- US and EU regions with pinned tenants and data zones.
- Tenant admin tokens, project ingest keys and SHA-256 hashed credentials.
- Tenant-scoped SQLite event store with idempotent ingest by event ID.
- Free/team/enterprise retention tiers.
- Standard-library HTTP API and `strelton cloud serve` CLI.

## Earlier wave (Stage 3)

Stage 3 complete. See `STAGE3_REPORT.md`.

- C24: deterministic delivery proof with virtual clock, seeded fake network,
  controlled threads and fork check. Nightly workflow runs one million inline
  seeds in ten shards.
- J12: performance regression gate with committed thresholds, JSONL history,
  published markdown and CI artifact.
- J15: release checklist, canary and rollback policy, RC validator and
  TestPyPI/PyPI trusted-publishing workflow.
- Fixed transport counter double counting and close overcounting found by the
  delivery proof.

## Earliest wave (Stage 2)

Stage 2 complete. See `STAGE2_REPORT.md`.

- A02: zero-config auto-instrumentation for Django, Flask, FastAPI,
  Starlette, Celery and SQLAlchemy, including the Django pre-import deadlock
  fix.
- D01: `strelton verify` with config, init, framework, error, message, log,
  metric, trace and transport stages.
- D05: policy-compliant `strelton migrate from-sentry` source importer. No
  runtime compatibility shim.
- J01: 17-framework conformance plus a CI presence gate.
- J02: CPython 3.9 through 3.15 matrix.
- J04: deterministic ingest simulator.
- J05: eight canary profiles with a stable digest.

## 1.5.x register follow-up (latest)

- Fixed free-text secret leakage: sensitive values under credential-like keys
  are collected before redaction and removed from messages, exception text and
  breadcrumbs. Regression: `tests/test_privacy_locals.py`.
- Fixed mechanism semantics: manual captures are `handled=true`; hook captures
  are `handled=false`. Regression: `tests/test_mechanism.py`.
- Single events now use the envelope wire format by default; raw JSON is an
  explicit `wire_format="event"` fallback. Client reports default on.
- Transport stats expose `health`, `health_reason`, `breaker_state` and
  `breaker_opens`; retryable failures remain spooled and balanced.
- Tuned the GIL hand-off interval and avoided per-event context deep copies.
  100-thread dead-sink benchmark: ~19-20k events/s, p50 0.045 ms, p95 0.074 ms.
- Added a 20k instant-burst test with zero loss and a clean-wheel CI smoke job.
- Full suite: 260 passed, 21 skipped. Ruff, strict mypy and conformance pass.
- Wheel and sdist build, Twine check and clean-venv smoke pass for 1.5.1.

## Completed this session

- Security scan: the pushed branch contains no token-like literals. Redaction fixtures are assembled at runtime. Only `/workspace/project/.env` contains the raw GitHub token. No AKIA/ASIA, ARN, public IPv4 or instance ID in the Strelton worktree.
- Added `tools/secret_scan.py` and `tests/test_secret_scan.py`.
- Wired the scanner into `tools/verify.sh`, `.github/workflows/stage1-conformance.yml` and `.github/workflows/publish.yml`.
- Created `ITEMS.csv`, `STATE.md`, `SCOREBOARD.md`, `ASSUMPTIONS.md`.
- Completed A01: 17/17 native framework conformance tests with field assertions.
- Completed B05/B06: request context privacy and transaction naming for all events.
- Completed A02: import-hook auto-instrumentation for Django, Flask, FastAPI/Starlette, Celery and SQLAlchemy; disabled/default options; CLI init --framework; zero-code tests.

## Next item

Stage 5 is complete. The remaining work is horizontal scale: Postgres/ClickHouse stores and company compliance operations. Billing and payments are out of scope after ADR 0099.

## Blockers

None for code. The first one-million-seed nightly run needs GitHub Actions, and TestPyPI/PyPI publication needs the owner trusted-publisher configuration; do not publish or tag from this workspace.
