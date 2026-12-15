# Strelton Python SDK

**Pure-Python observability for applications, jobs and AI/ML workloads.**

[![PyPI](https://img.shields.io/pypi/v/strelton.svg)](https://pypi.org/project/strelton/)
[![Python](https://img.shields.io/pypi/pyversions/strelton.svg)](https://pypi.org/project/strelton/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/strelton/py/blob/master/LICENSE)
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

Strelton installs the `strelton` and `strelton-run` entry points. Use
`strelton doctor`, `strelton manifest`, `strelton explain`, `strelton deps
inventory` and `strelton deps audit` for diagnostics. Every command supports
`--json`.

## Community

- [Contributing](https://github.com/strelton/py/blob/master/CONTRIBUTING.md)
- [Code of Conduct](https://github.com/strelton/py/blob/master/CODE_OF_CONDUCT.md)
- [Security policy](https://github.com/strelton/py/blob/master/SECURITY.md)
- [Changelog](https://github.com/strelton/py/blob/master/CHANGELOG.md)
- [Releases](https://github.com/strelton/py/releases)

## License

MIT. See [LICENSE](https://github.com/strelton/py/blob/master/LICENSE).
