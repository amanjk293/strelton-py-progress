# Deploying Strelton Cloud

Stage 5 makes the control plane durable and deployable. This directory contains
a container image, a Compose file and Kubernetes manifests. The reference store
is SQLite on a single persistent volume; it is not a horizontally scaled
database.

## Container

```sh
export STRELTON_CLOUD_ADMIN_TOKEN="bra_sa_..."
docker build -f deploy/Dockerfile -t strelton-cloud:latest .
docker run --rm -p 8080:8080 \
  -e STRELTON_CLOUD_ADMIN_TOKEN \
  -v strelton-cloud-data:/data \
  strelton-cloud:latest
```

`GET /ready` returns `200` when the server is accepting requests. `GET /health`
returns regions, retention tiers, tenant count and the configured rate limit.

## Compose

```sh
export STRELTON_CLOUD_ADMIN_TOKEN="bra_sa_..."
docker compose -f deploy/docker-compose.yml up --build
```

## Kubernetes

Create the namespace and secret first. Do not commit the real secret.

```sh
kubectl apply -f deploy/k8s/namespace.yaml
kubectl create secret generic strelton-cloud-secrets \
  --namespace strelton-cloud \
  --from-literal=STRELTON_CLOUD_ADMIN_TOKEN="$STRELTON_CLOUD_ADMIN_TOKEN"
kubectl apply -k deploy/k8s
kubectl -n strelton-cloud rollout status deployment/strelton-cloud
```

The deployment uses one replica, a `Recreate` strategy and a
`ReadWriteOnce` volume because SQLite is the reference store. Run more than one
replica only after replacing the store with Postgres or another shared
database.

## Backups and retention

Back up the SQLite file and its WAL sidecar together, or stop the process first.
`POST /api/v1/maintenance/purge` applies each tenant plan's retention window.
Tenant export and deletion are available at
`GET /api/v1/tenants/{tenant}/export` and `DELETE /api/v1/tenants/{tenant}`.

## Production gaps

- SQLite is single-writer and single-node. Move `CloudEventStore` and
  `CloudMetadataStore` to Postgres and ClickHouse before horizontal scaling.
- Billing, invoices and payment processing are not part of the SDK.
- TLS, WAF, DNS, backups, monitoring and incident response belong to the hosting
  platform. The manifests expose health and readiness but do not provision them.
