# Framework and library integrations

Strelton ships a framework-neutral core plus optional adapters. The adapters
are import-safe: importing a framework that is not installed never fails, and
the SDK never raises into application code.

## Web frameworks

| Framework | Adapter | Auto-install | Error capture | Transactions | Request context |
|---|---|---:|---:|---:|---:|
| Django | `strelton.integrations.frameworks` | yes | yes | WSGI/ASGI | yes |
| Flask | `strelton.integrations.frameworks` | yes | yes | WSGI | yes |
| FastAPI | `strelton.integrations.frameworks` | yes | yes | ASGI | yes |
| Starlette | `strelton.integrations.frameworks` | yes | yes | ASGI | yes |
| Quart | `strelton.integrations.frameworks` | yes | yes | ASGI | yes |
| Litestar | `strelton.integrations.frameworks` | yes | yes | ASGI | yes |
| BlackSheep | `strelton.integrations.frameworks` | yes | yes | ASGI | yes |
| Falcon | `strelton.integrations.frameworks` | yes | yes | WSGI/ASGI | yes |
| Bottle | `strelton.integrations.frameworks` | yes | yes | WSGI | yes |
| Pyramid | `strelton.integrations.frameworks` | yes | yes | WSGI | yes |
| CherryPy | `strelton.integrations.frameworks` | yes | yes | WSGI | yes |
| Hug | `strelton.integrations.frameworks` | yes | yes | WSGI | yes |
| aiohttp | `strelton.integrations.frameworks` | yes | yes | native | yes |
| Sanic | `strelton.integrations.frameworks` | yes | yes | native | yes |
| Tornado | `strelton.integrations.frameworks` | yes | yes | native | yes |
| Robyn | `strelton.integrations.frameworks` | yes | yes | native | yes |
| Reflex | `strelton.integrations.frameworks` | yes | yes | native | yes |

Set `auto_instrument=False` and wrap the application explicitly when an
application needs full control over middleware order.

## Background work

| Library | Adapter | What is captured |
|---|---|---|
| Celery | `strelton.integrations.celery_integration` | task spans, failures, retries |
| RQ | `strelton.integrations.queues` | enqueue and worker spans |
| Dramatiq | `strelton.integrations.queues` | actor spans |
| Huey | `strelton.integrations.queues` | task spans |
| ARQ | `strelton.integrations.queues` | job spans |
| APScheduler | `strelton.integrations.apscheduler` | scheduled job spans |
| Scrapy | `strelton.integrations.scrapy_integration` | request and item spans |
| Dagster | `strelton.integrations.orchestration` | run, asset and op spans |

## Data and messaging

| Library | Adapter | What is captured |
|---|---|---|
| SQLAlchemy | `strelton.integrations.db` | query spans, N+1 counts, sanitized SQL |
| DB-API | `strelton.integrations.db` | query spans and duration |
| Redis | `strelton.integrations.queues` | command spans |
| Kafka | `strelton.integrations.messaging_auto` | publish and consume spans |
| RabbitMQ | `strelton.integrations.messaging_auto` | publish and consume spans |
| NATS | `strelton.integrations.messaging_auto` | publish and consume spans |
| SQS/SNS | `strelton.integrations.messaging_auto` | publish and consume spans |
| Pub/Sub | `strelton.integrations.messaging_auto` | publish and consume spans |
| Azure Service Bus | `strelton.integrations.messaging_auto` | publish and consume spans |
| GraphQL | `strelton.integrations.graphql` | operation and resolver spans |
| gRPC | `strelton.integrations.grpc` | client and server spans |

## HTTP clients

`strelton.instrument_http()` instruments `requests`, `httpx` and `urllib3`
when those libraries are already imported. Query strings, headers and bodies
are not captured; only scheme, host, port and path are recorded.

## AI and data workloads

The `strelton.ai` namespace covers provider calls, agent frameworks, vector
stores, training runs, model serving, evaluations and data jobs. These
adapters are count- and duration-oriented by default and do not retain prompt
text, documents, tensors or dataset rows.

## Adding an integration

1. Keep the adapter import-safe and idempotent.
2. Never let the SDK exception escape into application code.
3. Capture only metadata, never request bodies, headers, SQL parameters or
   user content unless the caller explicitly opts in.
4. Add a conformance test that exercises the real package, not a mock.
5. Register the integration with `strelton.integrations.registry`.
