# REMAINING — status of every item in the master brief

Brief: `improvements.txt` (8.4 KB, branch `redaction/platform-tokens`).
Audit date: 2026-12-23. HEAD when written: `da7e7290`.

Status words, used strictly:

- **DONE** — implemented and covered by a test that runs in the gate.
- **PRESENT** — code exists and is reachable, but this session did not re-measure
  it end to end. Not a claim of correctness, only of existence.
- **OFF BY DEFAULT** — implemented but switched off, so the brief's user-visible
  behaviour does not happen unless configured.
- **OPEN** — checked and absent.
- **UNTESTED** — no evidence either way. Never read as "works".

Nothing here is called a WIN. The brief requires 10-run medians from fresh
processes for that word, and this audit did not run the arena.

## P0. Tail latency (largest loss)

| Item | Status | Evidence |
| --- | --- | --- |
| Trace the slowest 1% (stage timings, py-spy, GC, lock waits) | **OPEN** | No py-spy capture or stage-timing profile exists in the repo. The only latency artefact is `init()` import profiling (D87/D88). |
| Sender holds GIL while serialising or gzipping | **HYPOTHESIS** | Not tested. `_send_batch` serialises on the sender thread by construction; nothing measures GIL hold time. |
| Lock contention between capture and sender | **HYPOTHESIS** | `Transport._lock` guards counters only, by reading, but `stats()` and `_note_delivery_status` both take it; no contention measurement. |
| Flush or batch wake-up on the request thread | **HYPOTHESIS** | `mode="thread"` is the default and queues without waiting; the burst path (`_enqueue` → `_drop_oldest` under pressure) can run on the caller. Not measured. |
| GC pauses from retained frames/locals/events | **HYPOTHESIS** | No gc callback trace. |
| Redaction or source reading uncached | **HYPOTHESIS** | No cache measurement. |

134 compiled regexes are built at import (43 ms of that is `re.compile`), which
is an import cost, not a request cost; it does not explain p99.

## P1. Fair rerun

| Item | Status | Evidence |
| --- | --- | --- |
| `transport_queue_size=1000` for Sentry | **OPEN** | Not set anywhere; baseline still predates the fix. |
| Report defaults separately | **OPEN** | No second labelled column in any score file. |
| p99.9, CPU time, allocations, concurrency 1/10/100 | **OPEN** | `SCOREBOARD.md` has p50/p99 and throughput only. |
| Sentry SIGTERM hang: harness or SDK | **UNTESTED** | No probe written. |
| Regenerate every score after the latest fixes | **OPEN** | Scores predate `092eaedc`; do not quote them. |

## P2. Bounded memory (open defect)

| Item | Status | Evidence |
| --- | --- | --- |
| Enforce `max_queue` by count AND bytes, including in-flight batches | **OPEN** | `max_queue` (count) is enforced via `_enqueue`/`_drop_oldest`; there is no byte ceiling and no `max_queue_bytes` config. In-flight batches are not counted in `queued`. |
| Overflow: spool if enabled, else drop by a documented policy and count it | **PRESENT** | `spool_on_overflow=True` by default, `spool_max_events=100000`, drops counted per reason. |
| `test_queue_backlog_is_bounded` without xfail | **OPEN** | No such test exists in `tests/` under that name; the backlog gap is unowned. |

Note: a byte ceiling cannot be bolted on cheaply. `enqueue` stores raw dicts and
only serialises when the queue is already deep (`queue_compact_after`), so sizes
are unknown for the first events. A correct design either serialises at
admission (a measured hot-path cost) or tracks size with a cheap estimator. This
is a design task, not a one-line guard, and a wrong bound is worse than none.

## P3. Delivery

| Item | Status | Evidence |
| --- | --- | --- |
| 401: decide, recover after key correction, log once | **DONE** | Commit `53a2024b`. First 401/403 in an outage logs one warning on `strelton.transport`; `stats()` gains `auth_rejected`, `auth_recovered`, `auth_blocked`; `health_reason="auth_rejected"`; the next accepted delivery clears the flag and re-arms the warning. Test: `test_rejected_key_warns_once_and_recovers_after_the_key_is_fixed` drives 401, 401, 200, 401 against a local server. |
| Safe default spool: size cap, permissions, redaction before disk, opt-out | **PRESENT** | `spool_on_overflow=True`, `spool_max_bytes=100MB`, `spool_fsync`, events finalised (redacted) before spool. Permissions and the redaction-before-disk assertion were not re-checked this session. |
| `os._exit` and segfault with spool on; document hard limits | **UNTESTED** | No test for `os._exit`. SIGKILL spool recovery has a test. |
| 0% loss on graceful and SIGTERM at 1k/10k/100k | **UNTESTED** | Only smaller scales are covered. |

## P4. Capture coverage

| Item | Status | Evidence |
| --- | --- | --- |
| asyncio unretrieved task errors | **DONE** | `core/hooks.py` sets the handler on the running loop and on every loop created later, by wrapping `asyncio.events.new_event_loop` and `asyncio.new_event_loop` at `install()` and restoring both at `uninstall()`; each late loop keeps its own previous handler through a weak map, so delegation stays correct. `tests/test_async_stack.py` proves a task that nobody awaits on a loop created after `init` is reported, and that uninstall puts the factory back. Loops already running in another thread are still out of reach by design. |
| RQ worker failures | **PRESENT** | `integrations/queues.py`; `tests/test_integrations_real.py::test_rq_real` (needs redis/fakeredis). |
| Huey immediate mode | **PRESENT** | `integrations/queues.py`; real test gated on `huey`. Immediate mode specifically: not isolated by a test. |
| APScheduler | **PRESENT** | `integrations/apscheduler.py` + real test. |
| eventlet greenlets | **DONE, WITH A FOLLOW-UP** | `runtime/green.py` detects eventlet/gevent patching and flags the only unsafe combination (threads green, sockets blocking) once, in `stats()` and in `doctor`; a real `stats()` `AttributeError` under eventlet was found and fixed (D94, `tests/test_green_runtime.py`). Follow-up A2 in `NEXT.md`: delivering through `eventlet.tpool` so the unsafe case works instead of warning. |
| PyInstaller one-file (silent today) | **PRESENT, UNVERIFIED** | `runtime/deployment.py` reports `frozen`/`frozen_kind`, but there is no one-file smoke test and no `sys._MEIPASS`-specific path handling. "Silent" in the brief is unexplained. |
| boto3 ClientError + botocore hook crash | **PRESENT** | `integrations/messaging_auto.py` patches `botocore.client.BaseClient._make_api_call`; `tests/test_sqs_integration.py`. The crash the brief saw is not reproduced. |
| Pyramid: real exception primary, not HTTPNotFound | **PRESENT** | `integrations/frameworks.py::install_pyramid`, auto-installed by `frameworks_auto.py`. The HTTPNotFound-as-primary behaviour is not asserted by a test. |
| Jupyter cell errors | **PRESENT** | `runtime/notebooks.py` (`detect_notebook_environment`, `is_notebook`). Error capture inside a live kernel: no test. |
| Redis breadcrumbs | **PARTIAL** | `integrations/db.py::instrument_redis` emits spans (`tests/test_integrations_real.py::test_redis_real`, env-gated). No breadcrumb assertion. |

## P5. Quality and developer experience

| Item | Status | Evidence |
| --- | --- | --- |
| De-duplicate identical repeated errors, keep a count | **DECIDED: OFF BY DEFAULT** | `core/dedupe.py` with `DedupeResult`, `get_dedupe_stats`, `clear_dedupe`; `dedupe_window=1.0` collapses 120 identical captures to 1 delivered event. Measured across the field (`benchmarks/arena/dedupe.py` -> `docs/benchmarks/dedupe-defaults.json`): sentry, rollbar, bugsnag, honeybadger and strelton each deliver 120/120 identical repeats, so no competitor suppresses by default and the default stays `0.0` (D97). elastic/ddtrace/otel deliver only the 20 warmup captures in that harness regardless of iteration count, so they are excluded with a stated reason rather than counted as dedupe. |
| Reject or warn on an invalid plan value | **DONE** | A bad value inside a known option used to reach the transport, raise, and get swallowed by non-strict `init`, leaving the SDK disabled with one log line. `_validate_init_options` now rejects `mode`, `queue_policy`, `wire_format`, `wire_version`, `queue_encoding` and a bad `envelope_type` prefix with `ValueError` naming the option and the accepted values, and `wire_version=1` works instead of disabling the SDK (D99, `tests/test_init_option_values.py`). A bad DSN still returns `False` by design. |
| Source context lines in frames, redacted and cached | **PRESENT** | Frames carry source context; redaction applies to locals/messages. Cache behaviour not measured. |
| Grouping test set: false merges and false splits | **PARTIAL** | Grouping tests exist; no labelled false-merge/false-split corpus found. |
| Fork and thread safety stress; no flaky tests | **PRESENT** | Fork handling in `_facade` (`_FORK_HANDLER_INSTALLED`), fork stress in the delivery-proof workflow; `tests/test_ultimate.py` covers race checks. Flakiness not measured over repeats. |
| Explain skipped tests; type check, lint, fuzz, pip-audit, bandit | **PARTIAL** | mypy, ruff, fuzz (`tests/test_fuzz_robustness.py`) all green in the gate. Skips (82) are explained only per-test by `importorskip`/env guards; there is no summary page. pip-audit and bandit are not in `tools/verify.sh`. |
| CI fails on speed, memory or delivery regression | **PARTIAL** | `.github/workflows/` has `delivery-proof.yml`, `edge-os.yml`, `integration-tests.yml`, `stage1-conformance.yml`. A wall-clock latency gate would be flaky on shared runners; not implemented. |
| Quickstart, Sentry migration guide, troubleshooting page | **DONE** | Quickstart: `README.md` "Quick Start". Troubleshooting: `docs/guides/troubleshooting.md`. Sentry guide: `docs/migration/sentry.md`, added in `da7e7290`, every claim executed first (`configure_scope(tags/extra)`, `before_send(event, hint)` sees redacted text, `STRELTON_IGNORE_ERRORS`, event id return, CLI flags). |
| `init()` from 123 ms to <= 50 ms | **OPEN** | Measured 130.7 ms wall, ~95-110 ms of it module import; `re.compile` alone is 43 ms over 136 calls (D88). No fix attempted; D88 records why re-compilation was not attacked blindly. |

## P6. Other vendors

All **UNTESTED** this session. Honeybadger, Bugsnag, Elastic APM and Rollbar have
one-request probes at best; New Relic and ddtrace have no comparison. The arena
(`benchmarks/arena/run.py`) is configured for the 9 SDKs; the runs are not in
this audit.

## P7. Features

**OPEN.** No feature table regenerated from current vendor docs. Tracing, logs,
profiling, cron monitoring, context, breadcrumbs, sampling, scrubbing and
integrations exist in some form (see `docs/reference/API.md`), but there is no
gap ranking by user value and effort.

## P8. Environments

**UNTESTED.** Python 3.13 on Linux is what the gate runs. 3.9-3.12 and 3.14 are
built (`__pycache__` shows 3.9/3.12/3.13 artefacts) but not gated here; PyPy,
free-threaded, Windows, macOS, uWSGI, Gunicorn preload, real Redis/PostgreSQL,
Docker, Kubernetes and serverless are not exercised in this session.

## Stress proof

**OPEN.** Payload ladder (1 KB/100 KB/5 MB), stack depth (10/100/1000),
concurrency (1/10/100/1000), 1k/10k/100k errors, and server modes
(fast/50 ms/1 s/down/401/429/500) are covered piecemeal by unit tests, not as
one matrix. Independent clean-agent rerun: not done.

## What changed this session

1. `53a2024b` — 401/403: one warning per outage, `auth_rejected` /
   `auth_recovered` / `auth_blocked` in `stats()`, `health_reason="auth_rejected"`,
   recovery on the next accepted delivery. Test drives the full cycle.
2. `da7e7290` — `docs/migration/sentry.md`, linked from the migration index,
   with every claim verified by running it.
3. Profiling of `init()` recorded as D87/D88 in `DECISIONS.md`.

## Next five actions, in order

1. P4 eventlet: detect `eventlet.monkey_patch()` (check `threading` module
   identity) and either use the original thread or document the stall; this is
   the only capture item verified absent.
2. P2 byte ceiling: design first (size tracking strategy), then the xfail-style
   backlog test, then the guard.
3. ~~P4 asyncio: instrument loops created after `init()`~~ DONE (D95): both
   `asyncio.events.new_event_loop` and `asyncio.new_event_loop` are wrapped at
   install and restored at uninstall.
4. P5 dedupe: decide whether the count-preserving suppression becomes the
   default; it is implemented and off.
5. P0: stage-timing profile of the p99 request path before touching the
   transport; the current p99 loss has no evidence yet.
