# Stage 5 report — cloud production readiness

> Historical report. Billing, invoices and payment webhooks were removed by ADR
> `0099-remove-cloud-billing-payments.md`; `strelton.cloud.billing` and
> `strelton.cloud.payments` no longer exist. Persistence, audit, export,
> deletion, retention purge, rate limiting and deployment remain.

Stage 5 closes the gaps listed as Stage 4 exclusions. ADR
`0098-stage5-cloud-production-readiness.md` records the scope.

## Delivered

- Persistent tenant and project metadata in SQLite. A restart rehydrates the
  registry, tenant admin tokens, project ingest keys and tenant status.
- Persistent audit entries; duplicate events are stored once.
- Audit log for tenant, project, status, export, delete and purge
  actions. Entries contain actor labels, never raw tokens or ingest keys.
- Tenant export, exact-confirmation tenant deletion, project deletion and
  plan-based retention purge.
- Optional per-project token-bucket rate limiting with `429 rate_limited` and
  `Retry-After`.
- Request IDs on every HTTP response.
- Container image, Compose file, Kubernetes namespace/PVC/deployment/service/
  network policy, readiness and liveness probes.
- Load/restart proof: `tools/cloud_load.py` sends concurrent events, verifies
  exact event counts and reopens the same SQLite file to check tenants, keys
  and duplicate replay.
- Stage 5 CI workflow for tests, load proof, manifest parsing and container
  readiness.

## Files

| File | Purpose |
|---|---|
| `packages/strelton/cloud/metadata.py` | Durable tenants, projects and audit |
| `packages/strelton/cloud/limits.py` | Token-bucket rate limiter |
| `packages/strelton/cloud/control.py` | Lifecycle, export/delete, purge and audit operations |
| `packages/strelton/cloud/api.py` | Stage 5 routes, request IDs and readiness |
| `tools/cloud_load.py` | Concurrent load and restart-persistence proof |
| `tests/test_cloud_stage5.py` | Persistence, lifecycle, rate limiting, audit and HTTP tests |
| `deploy/Dockerfile` | Non-root container image |
| `deploy/docker-compose.yml` | Local deployment with a persistent volume |
| `deploy/k8s/` | Namespace, PVC, deployment, service and network policy |
| `.github/workflows/stage5-cloud.yml` | Stage 5 CI |

## Verification

```text
PYTHONPATH=packages .venv-stage1/bin/python -m pytest -q tests/test_cloud_stage4.py tests/test_cloud_stage5.py
28 passed

PYTHONPATH=packages .venv-stage1/bin/python -m pytest -q
386 passed, 36 skipped

PYTHONPATH=packages .venv-stage1/bin/python tools/cloud_load.py --events 1000 --workers 8
{"accepted": 1000, "after_count": 1000, "before_count": 1000,
 "duplicate_replay": true, "ok": true, ...}

uvx ruff check packages/strelton/cloud packages/strelton/cli.py tools/cloud_load.py tests/test_cloud_stage5.py
All checks passed!

uvx mypy packages/strelton/cloud
Success: no issues found in 11 source files

docker build -f deploy/Dockerfile -t strelton-cloud:stage5 .
docker run ... strelton-cloud:stage5
GET /ready -> 200
POST /api/v1/tenants -> 201
POST /api/v1/tenants/{tenant}/projects -> 201
POST /api/v1/ingest/{project}/events -> 202
GET /api/v1/tenants/{tenant}/events -> 200
container user -> uid=10001(strelton)
```

## Deliberate limits

- SQLite is single-writer and single-node. The Kubernetes deployment is one
  replica with a `ReadWriteOnce` volume. Postgres and ClickHouse are the next
  scale step.
- The payment webhook is provider-neutral. A real provider's event identifiers
  and signature format must be mapped at the edge.
- TLS, WAF, DNS, backups, monitoring, SOC 2, ISO 27001 and HIPAA remain hosting
  or company work, not SDK code.
