# Strelton Python SDK

**Pure-Python observability for applications, jobs and AI/ML workloads.**

[![PyPI](https://img.shields.io/pypi/v/strelton.svg)](https://pypi.org/project/strelton/)
[![Python](https://img.shields.io/pypi/pyversions/strelton.svg)](https://pypi.org/project/strelton/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/strelton/py/blob/1.4-phase1/LICENSE)
[![Typed](https://img.shields.io/badge/typing-py.typed-blue.svg)](https://peps.python.org/pep-0561/)

Strelton captures errors, logs, traces, metrics, sessions and job check-ins
through one small, typed API. The core wheel is pure Python, has no runtime
dependencies, and sends data to any Strelton-compatible ingest endpoint.

## Install

```bash
python -m pip install --upgrade strelton
```

Optional integrations are available as extras:

```bash
python -m pip install "strelton[web]"
python -m pip install "strelton[jobs]"
python -m pip install "strelton[databases]"
python -m pip install "strelton[ai]"
python -m pip install "strelton[all]"
```

## Quick start

```python
import strelton

events = []

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    release="local",
    dry_run=True,
    handler=events.append,
)

try:
    1 / 0
except ZeroDivisionError as exc:
    event_id = strelton.capture_exception(exc)
    print("captured", event_id)

strelton.capture_message("checkout completed", severity="info")
strelton.flush(1.0)

print(events[0]["event_type"], events[0]["message"])
strelton.close()
```

`handler` receives every event after privacy filtering and before transport.
Use it for local pipelines and debugging. In production, omit `dry_run` and
`handler` and configure a real DSN.

## Configure

```bash
export STRELTON_DSN="https://bra_live_your_key@strelton.io/42"
export STRELTON_ENVIRONMENT="production"
export STRELTON_RELEASE="$(git rev-parse --short HEAD)"
```

```python
import os
import strelton

strelton.init(
    dsn=os.environ["STRELTON_DSN"],
    environment=os.environ["STRELTON_ENVIRONMENT"],
    release=os.environ.get("STRELTON_RELEASE"),
    traces_sample_rate=0.1,
)
```

The DSN format is `https://PUBLIC_KEY@HOST/PROJECT_ID`. Runtime ingest keys
start with `bra_pub_`, `bra_live_`, or `bra_test_`. Management keys with
`bra_pat_` or `bra_sa_` are rejected by `init`.

For a self-hosted endpoint, add the host to the allowlist:

```bash
export STRELTON_ALLOWED_HOSTS="ingest.example.com,telemetry.example.com"
```

## What it captures

- Exceptions, messages and custom events
- Structured logs and breadcrumbs
- Distributed traces and spans
- Counters, gauges, distributions and timings
- Sessions and background job check-ins
- AI/LLM calls, training runs, model serving and vector stores
- Runtime health, profiles and operational diagnostics

Redaction runs in-process before serialization and cannot be disabled. Request
bodies, cookies, local variables, environment values, SQL parameters, prompts
and file contents are not collected unless an explicit allowlist enables them.

## Integrations

Strelton ships optional adapters for:

- Web: Django, Flask, FastAPI, Starlette, ASGI, WSGI, aiohttp, Sanic, Tornado
- Jobs and queues: Celery, APScheduler, RQ, Dramatiq, Huey, ARQ, Kafka, RabbitMQ
- Data: DB-API, SQLAlchemy, Django ORM, Redis, PyMongo, asyncpg, psycopg
- AI/ML: OpenAI, Anthropic, Gemini, LangChain, LlamaIndex, vector stores, GPUs
- Serverless: AWS Lambda and Azure Functions
- Plotting: Matplotlib

Adapters load only when their third-party package is installed and the
integration is enabled. The core package never imports them eagerly.

## CLI

```bash
strelton doctor
strelton manifest
strelton explain <event-id>
strelton deps inventory
strelton deps audit
```

Every command supports `--json`.

## Development

```bash
bash tools/verify.sh
PYTHONPATH=packages:tools python3 -m drillkit
```

`verify.sh` runs conformance, Ruff and mypy. Drills exercise real runtime
behavior against local and fault-injected ingest endpoints.

## Community

- [Contributing](https://github.com/strelton/py/blob/1.4-phase1/CONTRIBUTING.md)
- [Code of Conduct](https://github.com/strelton/py/blob/1.4-phase1/CODE_OF_CONDUCT.md)
- [Security policy](https://github.com/strelton/py/blob/1.4-phase1/SECURITY.md)
- [Changelog](https://github.com/strelton/py/blob/1.4-phase1/CHANGELOG.md)
- [Releases](https://github.com/strelton/py/releases)

## License

MIT. See [LICENSE](https://github.com/strelton/py/blob/1.4-phase1/LICENSE).
