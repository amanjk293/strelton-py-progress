# Test suite: what runs, what skips, and how to run the skipped parts

`bash tools/verify.sh` runs the suite as:

```
PYTHONPATH=packages:. uv run --with pytest --with requests --with httpx \
  --with flask --with bottle --with fastapi --with eventlet --with gevent pytest -q
```

On this host that is **1010 passed, 107 skipped in 262 s** (measured 2026-12-26; the passed figure
moves with every new test, the skip table below does not). The framework and
HTTP packages in that line are the reason flask, bottle and fastapi rows are exercised while django,
falcon, tornado and the rest are not. `eventlet` and `gevent` are in the line for the green-runtime
tests: leave them out and `tests/test_green_runtime.py` adds five skips (four eventlet, one gevent).

## Where the 107 skips come from

Audited from the junit XML of that exact command, not estimated:

| Group | Tests | Why |
|---|---|---|
| `pytest.importorskip` inside a test | 73 | 36 distinct packages |
| Whole module needs a package | 14 | module-scope `importorskip`: azure servicebus, celery, dagster, django ninja, langchain, llama_index, matplotlib, messaging real packages, nats, otel bridge, pub/sub, sqs, sqlalchemy spans, weaviate |
| Framework presence matrix | 13 | `tests/test_framework_presence.py`, the frameworks the gate does not install |
| `needs uvicorn and django installed` | 5 | `tests/test_django_deploy.py` |
| kafka client not importable | 1 | `tests/test_integrations_real.py` |
| Full parity matrix | 1 | `STRELTON_ULTIMATE_FULL=1` |

The table is not prose that rots: `tools/verify.sh` writes the junit XML of the gate run and
`tools/skip_audit.py` compares the skipped total and every row above against it, failing the gate
when a skip appears, disappears or stops matching its group. Regenerate the numbers by rerunning the gate;
if a new kind of skip shows up, the audit names it as unclassified rather than silently counting it.

The missing packages behind the 73: django (11), blacksheep (4), falcon (4), litestar (4), quart (4),
sanic (4), tornado (4), aiohttp (3), pyramid (3), cherrypy (2), fakeredis (2), hug (2), reflex (2),
robyn (2), and one each of agents, agno, `airflow.sdk.bases.operator`, apscheduler, asyncpg,
autogen_agentchat, aws_lambda_powertools, `azure.functions`, celery, crewai, dramatiq, huey, pika,
`prefect.tasks`, psycopg, pydantic_ai, pymongo, pymysql, redis, semantic_kernel, sqlalchemy,
`temporalio.client`.

None of these skips are permanent. Measured, not assumed: adding two of them to the same invocation
turns four skips into four passes.

```
$ PYTHONPATH=packages:. uv run --with pytest --with tornado --with falcon \
    pytest tests/test_framework_error_conformance.py -q -k "falcon or tornado"
4 passed, 25 deselected in 0.34s
```

hug, robyn and reflex were probed on 2026-12-25 with hug 2.7.0, robyn 0.88.0, reflex 0.12.1.post1 and
httpx 0.29.0 installed:

```
$ PYTHONPATH=packages:. <venv>/bin/python -m pytest tests/test_framework_error_conformance.py \
    -q -k "hug or robyn or reflex"
6 passed, 26 deselected
```

Six, not three: each of the three now has an explicit-instrumentation test and an
auto-instrumentation test. The auto tests were added because the auto path was dead code - hug's patch
was silently undone by hug's own import and robyn's installer imported a module that no longer exists
(D109). robyn and reflex auto tests run their scenario in a child interpreter: robyn starts a process
pool and reflex allows one `App` per process, so a second one inside pytest aborts the whole run
(`Fatal Python error: Aborted` from `robyn/processpool.py`).

## Proving the claims for a run

`CLAIMS.md` is generated from the test definitions: a row is `VERIFIED` because a named real-library test
exists for it. To see which rows a particular run actually proved, point the claims check at that run's
junit XML:

```
PYTHONPATH=packages:. uv run --with pytest --with django --with falcon pytest \
  tests/test_framework_error_conformance.py --junitxml=/tmp/junit.xml
python3 tools/claims.py --check --junit /tmp/junit.xml
```

It prints one line per row the run did not prove, separating `was skipped in this run` (install the package
and rerun) from `failed in this run` and `is absent from this run` (the file was not collected). With the
gate's packages and three extra framework test files selected, 23 of the 43 rows were proven here, hug,
robyn and reflex skipped, and the service rows (PostgreSQL, MySQL, MongoDB, Redis, RabbitMQ, Redpanda) were
absent - no environment on this host runs those servers.

## Order and flakiness

The suite is order-dependent by accident, not by design, so it is worth knowing what was measured.
Four runs on 2026-12-23:

| Environment | Order | Result |
|---|---|---|
| `.venv` (numpy, django, falcon, ... installed) | file order, twice | 945 passed, 44 skipped, identical both times |
| `.venv` | files in reverse order | 945 passed, 44 skipped |
| gate env (the `uv run --with ...` line above) | `pytest-randomly`, seed 20261223 | 857 passed, 111 skipped |

Those are the numbers after two real coupling bugs were fixed, both found by running other orders:

- **Reverse file order failed 5 tests** with a span leaking across tests. `test_flush_waits_for_in_flight_spans`
  started a span in the main thread and finished it on a worker; `Span.finish()` resets the contextvar with
  the token it saved, and a token cannot be reset from another context, so the span stayed current for the
  rest of the session (824 later teardowns saw it). It now starts the span with `bind=False`, and the
  victims - `test_log_outside_span_has_no_trace_ids`, `test_exception_outside_span_has_no_trace_ids`,
  `test_distribution_exemplar_has_no_span_outside_trace` - pass again.
- **Two django tests failed after `tests/test_integrations_real.py` ran first**, `500` where `404` was
  expected: `test_django_orm_real` was the first to call `settings.configure`, using `DEBUG=True` and no
  `ROOT_URLCONF`, and every later django test inherited that. It now configures completely, and
  `test_framework_error_conformance.py::_django_ready` re-asserts the settings it needs instead of
  trusting whatever is there.
- **Two tests hard-failed on a machine without optional packages** instead of skipping: the parity check
  treated a missing `fastapi` as a harness ERROR, and the flask verify test assumed flask was installed.
  The parity harness now reports `SKIP` for an absent framework and the verify test uses `importorskip`.

To reproduce: `pytest $(ls -r tests/test_*.py)`, or
`uv run --with pytest-randomly --with pytest python -m pytest tests -p randomly --randomly-seed=<n>`.
A span leak is visible in one run with a four-line plugin that records `tracing.current_span()` in
`pytest_runtest_teardown` and prints the node ids that left one behind.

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
reports 4 passed and 13 skipped for that file instead of 17 skipped, measured on 2026-12-26 with the
command above.
