# Test suite: what runs, what skips, and how to run the skipped parts

`bash tools/verify.sh` runs the suite as:

```
PYTHONPATH=packages:. uv run --with pytest --with requests --with httpx \
  --with flask --with bottle --with fastapi pytest -q
```

On this host that is **882 passed, 81 skipped in 246 s**. The five framework and HTTP packages in
that line are the reason flask, bottle and fastapi rows are exercised while django, falcon, tornado
and the rest are not.

## Where the 81 skips come from

Audited from the junit XML of that exact command, not estimated:

| Group | Tests | Why |
|---|---|---|
| Third-party package not installed | 51 | 37 distinct packages, each guarded by `pytest.importorskip` |
| Framework presence matrix | 13 | `tests/test_framework_presence.py`, the frameworks the gate does not install |
| Whole module needs a package | 13 | `pytest.importorskip` at module scope (azure servicebus, celery, dagster, langchain, llama_index, matplotlib, nats, otel bridge, pub/sub, sqs, weaviate, sqlalchemy spans, messaging real packages) |
| eventlet | 2 | greenlet runtime not installed |
| gevent | 1 | greenlet runtime not installed |
| Full parity matrix | 1 | `STRELTON_ULTIMATE_FULL=1` |

The missing packages behind the 51: django (7), aiohttp (2), blacksheep (2), fakeredis (2), falcon (2),
litestar (2), quart (2), sanic (2), tornado (2), and one each of agents, agno, airflow, apscheduler,
asyncpg, autogen_agentchat, aws_lambda_powertools, azure, celery, cherrypy, crewai, dramatiq, huey,
hug, kafka, pika, prefect, psycopg, pydantic_ai, pymongo, pymysql, pyramid, redis, reflex, robyn,
semantic_kernel, sqlalchemy, temporalio.

None of these skips are permanent. Measured, not assumed: adding two of them to the same invocation
turns four skips into four passes.

```
$ PYTHONPATH=packages:. uv run --with pytest --with tornado --with falcon \
    pytest tests/test_framework_error_conformance.py -q -k "falcon or tornado"
4 passed, 25 deselected in 0.34s
```

## Running a skipped group

Install the package the skip names and rerun the file, for example:

```
PYTHONPATH=packages:. uv run --with pytest --with django pytest tests/test_integrations_real.py -q
PYTHONPATH=packages:. uv run --with pytest --with eventlet pytest tests -q -k eventlet
```

Two environment switches change the meaning of a skip:

- `STRELTON_REQUIRE_FRAMEWORKS=1` turns a missing framework in `tests/test_framework_presence.py`
  into a failure instead of a skip, which is how CI pins the matrix it claims to support.
- `STRELTON_ULTIMATE_FULL=1` runs the 100-worker parity matrix in `tests/test_ultimate.py`.

`tests/test_framework_presence.py` previously skipped before checking whether the framework was
installed, so flask, fastapi, starlette and bottle skipped even in the gate environment that installs
them. It now asserts for anything present and only skips for what is genuinely missing: the gate run
reports 4 passed and 13 skipped for that file instead of 17 skipped.
