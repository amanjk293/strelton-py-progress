# AGENTS.md

The permanent rules for this repository are in [agent.md](agent.md). Read it first; it overrides this file wherever they conflict.

Development secrets are managed with `tools/secret_manager.py` and stored in the git-ignored `.secrets/` directory. Never commit credentials.

Work is tracked in `docs/workbook/PROGRESS.md`. Assurance comes from practical drills. The isolated `tests/` suite checks the public contract, README examples and packaging metadata; it does not replace drills and is excluded from the runtime conformance scan.

## Commands

Gate: `bash tools/verify.sh` (conformance, ruff, mypy, pytest).

Run full pytest in the foreground, or make child scripts reset SIGINT: POSIX shells start background jobs with SIGINT ignored (`SIG_IGN` survives exec), and `_facade` deliberately keeps an ignored SIGINT, so signal-flush tests hang. `tests/test_ultimate.py::test_sigint_flushes_queued_event` restores `default_int_handler` for this reason.

`tools/claims.py` requires the root `README.md` and `packages/strelton/README.md` to be byte-identical; edit both or the gate fails. Ad-hoc benchmark artifacts (`docs/benchmarks.md`, `history.jsonl`, `latest.json`) are not committed.

Drill: `PYTHONPATH=packages:tools python3 -m drillkit <name>`.

Full drill sweep: `drillkit all` needs optional framework extras that the base interpreter may not have. Create a dedicated venv (`uv venv /tmp/drillvenv` and `uv pip install --python /tmp/drillvenv/bin/python aiohttp tornado flask django fastapi starlette httpx requests celery`) and run `PYTHONPATH=packages:tools /tmp/drillvenv/bin/python -m drillkit all`. `gpu-soft` skips itself when torch is absent.

Benchmarks: `PYTHONPATH=packages:tools python3 tools/benchmark.py --sdk strelton --workers 100 --events 10000 --kind message --payload 0 --repeat 10 --json-out /tmp/bench.json`. Each repeat runs in a fresh process by default; use `--no-isolate` only for debugging. `--network` also reports transport queue wait separately from capture latency.

Redaction is always-on in `_facade._deliver`; configure it with `STRELTON_REDACTION_*` and verify it with the `redaction` drill.

Consent is checked before redaction in `_facade._deliver`; use `STRELTON_CONSENT_DEFAULT`, `set_consent`, `consent_scope` and `withdraw_consent`; verify with the `consent` drill.

Ed25519 verification and signed key bundle loading live in `strelton._remote`; verify with the `ed25519` drill. The bundle schema and trust anchor are provisional pending CR-PY-16.

Breadcrumbs are bounded and redacted in `strelton.breadcrumbs`; `init` installs the logging bridge and attaches breadcrumbs to events. Release/environment detection lives in `strelton.environment`; explicit settings win. Verify with the `breadcrumbs` drill.

Ignore lists and control-flow policy live in `strelton.filters`; deduplication and local fingerprints live in `strelton.dedupe`. `_deliver` applies them before consent and redaction. Verify with the `filters` drill. Dedupe is off by default on purpose (D97): sentry, rollbar, bugsnag, honeybadger and strelton each deliver 120/120 identical repeated captures at their defaults, and `queue_max_bytes` (D96) is the memory knob, not this. Re-measure with `python -m benchmarks.arena.dedupe --iterations 100 --json-out docs/benchmarks/dedupe-defaults.json`; it compares delivered counts across the arena SDK envs and needs them built.

ExceptionGroup trees and `__notes__` are captured by `strelton.stack` with bounded breadth, depth and notes. The `exceptions` and `notes` keys are provisional until CR-PY-02. Verify with the `exception-groups` drill.

Reloader detection lives in `strelton.reloader`; `init` skips watcher parents and `get_init_diagnostics()` reports attempts, duplicates and the detected role. Verify with the `reloader` drill.

Check-ins live in `strelton.jobs`; `strelton.monitor` is a context manager and sync/async decorator, and `strelton run` executes scripts or modules with auto-init, a check-in and a flush. Verify with the `jobs` drill.

AWS Lambda support lives in `strelton.serverless`: `lambda_handler` preserves the handler, emits one cold-start event and flushes after every invocation. Verify with the `serverless` drill.

Runtime health lives in `strelton.health`: interpreter, memory, descriptor, cgroup, GC callback and asyncio loop-lag facts. Importing the module does not start observers. Verify with the `health` drill.

Structured logs live in `strelton.logs`: `capture_log`, template extraction, an allowlisted standard logging handler, sampling and structlog/loguru/JSON adapters. Verify with the `logs` drill.

Metrics live in `strelton.metrics`: counters, gauges, sets, mergeable exponential histograms, cardinality guard, exemplars and sync/async timers. Verify with the `metrics` drill.

Sessions live in `strelton.sessions`: request and process modes, stale-marker crash detection, sampling and consent gating. Verify with the `sessions` drill.

Crash files live in `strelton.crashfiles`: faulthandler enablement, bounded crash-file parsing and delivery, watchdog dumps and exit classification. Verify with the `crashfiles` drill.

Database spans live in `strelton.db`: sanitised statements, fingerprints, DB-API/asyncpg/SQLAlchemy/Django/pymongo/redis adapters. Verify with the `db` drill.

Concurrency facts and stress helpers live in `strelton.concurrency`. The `concurrency` drill passes on the GIL build; free-threaded execution is still unproven in this sandbox.

Queue spans live in `strelton.queues`: publish/consume propagation, RQ/Dramatiq/Huey/ARQ/Kafka/RabbitMQ adapters. Verify with the `queues` drill.

Locals and source context are opt-in in `strelton.source_context`; `strelton sourcebundle` creates tenant-secret ZIPs. Verify with the `source-context` drill.

`strelton doctor` and `strelton manifest` are backed by `doctor.py` and `manifest.py`. Verify with the `doctor-manifest` drill.

N+1 detection and slow span markers live in `strelton.n_plus_one`. Verify with the `n-plus-one` drill.

Event explanation and import/dependency inventory live in `strelton.explain` and `strelton.inventory`. Verify with the `explain-inventory` drill.

Scheduler adapters and catch-up policy live in `strelton.schedulers`. Verify with the `schedulers` drill.

Framework adapters live in `strelton.frameworks`: Django and Flask use WSGI, FastAPI and Starlette use ASGI, plus aiohttp, Sanic, Tornado and secondary frameworks. Verify with the `frameworks` and `framework-integrations` drills.

Launcher detection for gunicorn, uvicorn, uWSGI, hypercorn and daphne lives in `strelton.launchers`. Verify with the `launchers` drill (pinned to CPython 3.12 for uWSGI threads).

Celery task instrumentation lives in `strelton.celery_integration`; `instrument_celery(app)` wraps each task's `run` and continues trace headers. Verify with the `celery` drill.

Performance-loop findings and explanations live in `strelton.performance_loop`; sampling and `sys.monitoring` profilers live in `strelton.profiling`. Verify with the `performance-loop` and `perf` drills.

The loopback local ingest server and inspector live in `strelton.local`. Verify with the `local-server` drill.

The framework wizard lives in `strelton.wizard`. Verify with the `wizard` drill.

Signed remote configuration and dynamic sampling live in `strelton.remote_config`. Verify with the `remote-config` drill.

Impact hashing lives in `strelton.impact` (`impact` drill). Dependency and configuration auditing lives in `strelton.dependency_audit` (`dependency-audit` drill). Cold-start analysis lives in `strelton.coldstart` (`coldstart` drill).

Disk spooling lives in `strelton.diskqueue` (`diskqueue` drill). Feature flags live in `strelton.feature_flags` (`feature-flags` drill). Pool observations live in `strelton.pools` (`pools` drill). Loop stall sampling lives in `strelton.loopwatch` (`loopwatch` drill).

Request accounting lives in `strelton.accounting` (`accounting` drill). Memory growth and OOM prediction live in `strelton.memory` (`memory` drill). The OpenTelemetry bridge lives in `strelton.otel_bridge` (`otel-bridge` drill).

Host agent identity, correlation and deploy envelopes live in `strelton.hostagent` (`hostagent` drill).

Git does not consume `GITHUB_TOKEN` by itself. Push with an inline credential helper:

```sh
python3 tools/secret_manager.py run -- bash -c 'git -c credential.helper="!f() { echo username=x-access-token; echo password=$GITHUB_TOKEN; }; f" push origin <branch>'
```

Tail sampling lives in `strelton.tail_sampling`; GraphQL and gRPC spans live in `strelton.graphql` and `strelton.grpc`. Verify with the `tail-sampling`, `graphql` and `grpc` drills.

AI provider telemetry lives in `strelton.ai` and agent/tool/retriever spans in `strelton.ai_agents`. Content is opt-in and tool arguments are never captured. Verify with the `ai` and `ai-agents` drills.

Orchestrator task spans live in `strelton.orchestration`. Database and concurrency advisors live in `strelton.db_advisor` and `strelton.concurrency_advisor`; guard metrics, refusal, approval and undo live in `strelton.verification`. Verify with the `orchestration`, `db-advisor`, `concurrency-advisor` and `verification` drills.

Security signals live in `strelton.security_signals`: audit-hook counts, secret names, `.env` modes, outbound destinations and unsafe import presence. Values and file contents are never collected. Verify with the `security-signals` drill.

Profiler breadth lives in `strelton.profiling`: sampling, async stacks, allocations, locks, monitoring and profile links. MCP instrumentation lives in `strelton.mcp`. Verify with the `profiling` and `mcp` drills.

Azure Functions support lives in `strelton.serverless.azure_function_handler`. Scrapy callbacks and Streamlit/Gradio app spans live in `strelton.scrapy_integration` and `strelton.data_apps`. Event replay lives in `strelton.replay`. Verify with the `azure-functions`, `data-apps` and `replay` drills.

Optional content capture lives in `strelton.attachments` and `strelton.print_capture`. Attachments are metadata-only unless the caller explicitly includes content; print capture is a context manager with redaction and caps. Verify with the `attachments` and `print-capture` drills.

Streaming and websocket spans live in `strelton.streaming`; SLO helpers in `strelton.slo`; worker health in `strelton.worker_health`; bounded disk usage in `strelton.disk_usage`; threshold alarms in `strelton.health_alarms`. Verify with the `streaming`, `slo`, `worker-health`, `disk-usage` and `health-alarms` drills.

AI token and cost budgets plus stream abort tracking live in `strelton.ai_budgets`. Provider feature flag adapters and flag change breadcrumbs live in `strelton.feature_flags`. Verify with the `ai-budgets` and `feature-flags` drills.

Luigi, Kedro, Snakemake and dbt adapters plus dataset counts live in `strelton.orchestration`. Verify with the `orchestration` drill.

Runtime modules are grouped by domain under `packages/strelton/`: `core`, `observability`, `runtime`, `integrations`, `ai` and `ops`. Put new code in the matching domain package. Compatibility shims for old top-level paths live in `packages/strelton/_compat/`; the package `__path__` includes it. Do not add logic there.

Internal imports are absolute (`from strelton.observability.tracing import start_span`) except within one domain. Run `bash tools/verify.sh` and the full drill suite after any move.

Training run summaries live in `strelton.ai.training_runs`: step time, throughput, checkpoint time, failure categories, restarts and status; no data or weights. Verify with the `training-runs` drill.

Data loading bottlenecks live in `strelton.ai.data_loading`: GPU idle ratio, input wait time and worker starvation hints; no input contents. Verify with the `data-loading` drill.

Opt-in threat pattern counters live in `strelton.ops.threat_signals`: SQL injection and SSRF-shaped counts with route and method totals; payloads are never stored. Verify with the `threat-signals` drill.

GUI exception hooks live in `strelton.integrations.gui`: detection by loaded module names, `sys.excepthook`, Tkinter callback and Qt notify wrappers, metadata-only by default. Verify with the `gui-frameworks` drill.

Host-agent out-of-process profiling lives in `strelton.observability.remote_profile`: explicit approval id, injected sender, bounded stack-only samples, denied and error statuses. Verify with the `remote-profile` drill.

Cloud ML job wrappers live in `strelton.runtime.ml_jobs`: Databricks, SageMaker, Vertex AI and Azure ML detection, driver and task counts, failure status, counts only. Verify with the `ml-jobs` drill.

Constrained runtimes live in `strelton.runtime.constrained`: Pyodide and Cloudflare Workers detection, capability record and `FetchTransport` for host-runtime fetch delivery. Verify with the `constrained-runtime` drill.

Release checks live in `tools/release_gate.py`: version alignment, clean tree, tag commit, wheel and sdist audit. Generated release metadata under `docs/release/` is ignored; PyPI publishing instructions live in `docs/TRUSTED-PUBLISHING.md`. Verify with the `release-gate` drill.

Python 3.9 is the runtime floor. Runtime modules use `from __future__ import annotations` where PEP 604 unions appear. Verify with `python3 tools/compat_matrix.py --write` and the `py39-compat` drill.

`tools/final_report.py --write` refreshes `docs/workbook/FINAL-REPORT.md` from the ledgers, drill registry and compatibility matrix.

`tools/pack_release.py --version 1.1.0 --artifacts-dir dist` builds the release bundle with docs, artifacts, `RELEASE.json` and `SHA256SUMS`; add `--evidence` for the full drill evidence bundle.

Reference SDK 3.1.0 parity lives in `strelton.crons` and `strelton.integrations.apscheduler`: monitor configs, generated check-in ids, APScheduler cron and interval conversion. HTTP server spans set standard request attributes at start in `strelton.integrations.web`. Verify with the `sdk-parity`, `jobs` and `schedulers` drills.

`tools/conformance.py` rejects comments, docstrings and static third-party imports anywhere under `packages/strelton`. Use `importlib.import_module` for optional dependencies and keep runtime modules comment-free.

Phase 1 integration work lives in `strelton.integrations.web`, `strelton.integrations.frameworks`, `strelton.integrations.db`, `strelton.integrations.otel_bridge`, `strelton.integrations.registry` and `strelton.observability.tracing`. HTTP client patches are installed by `strelton.init` even when tracing is disabled, and nested client layers collapse into one event. Verify with `tests/test_phase1_integrations.py` plus the `web`, `frameworks`, `framework-integrations`, `db`, `otel-bridge` and `tracing` drills using `PYTHONPATH=packages:tools`.

HTTP instrumentation is installed by `instrument_http` and `strelton.init`, and installs a guarded post-import hook so clients imported after initialization are still patched. Verify with the late-import subprocess case in `tests/test_phase1_integrations.py` plus the `tracing`, `web`, `frameworks` and `framework-integrations` drills.

Late-import instrumentation is centralized in `strelton.core.import_hook`: callbacks registered by HTTP and AI instrumentation run after the requested module finishes importing. AI provider instrumentation covers OpenAI, Anthropic, Gemini, Cohere, Groq, LiteLLM, Ollama, Mistral, Together, Fireworks and vLLM, including Anthropic content blocks and Gemini candidate parts. Verify with `tests/test_ai_instrumentation.py` and the `ai`, `ai-agents` and `tracing` drills.

LangChain and LangGraph instrumentation lives in `strelton.ai.langchain`: `StreltonLangChainHandler` emits chain, chat-model, tool and retriever spans/events, and `instrument_langchain()` patches `langchain_core` callback managers idempotently. `strelton.init` calls it automatically; a post-import callback covers later imports. Verify with `tests/test_ai_instrumentation.py` and the `ai`, `ai-agents` and `tracing` drills.

Vector-store instrumentation is automatic for Qdrant, Chroma, Pinecone and Milvus: `install_vector_store_instrumentation` patches client class methods on import and records operation timing, result counts, errors and store identity. `strelton.init` installs it with the event sink. Verify with `tests/test_ai_instrumentation.py` and the `vector-stores` drill.

LlamaIndex instrumentation lives in `strelton.ai.llamaindex`: `StreltonLlamaIndexHandler` maps `*StartEvent`/`*EndEvent` dispatcher events to `ai.llamaindex` spans, and `instrument_llamaindex()` registers it idempotently. `strelton.init` installs it automatically and the shared import callback covers later imports. Verify with `tests/test_ai_instrumentation.py` and the `ai` drill.

Agent framework instrumentation lives in `strelton.ai.agent_frameworks`: `instrument_agent_frameworks` wraps CrewAI, PydanticAI, AutoGen, Semantic Kernel, Agno and OpenAI Agents runner methods with `ai.agent` spans, preserving classmethod/staticmethod descriptors and handling async methods. `strelton.init` installs it with the event sink and the shared import callback covers later imports. Verify with `tests/test_ai_instrumentation.py` and the `ai-agents` drill.

Default AI pricing is available through `PriceTable.with_defaults()`; `strelton.init` installs it with the event sink so `ai` events carry estimated cost and token counts. Weaviate is instrumented at the `_QueryCollection`, `_DataCollection` and `_AggregateCollection` manager classes; the optional real-package test is `tests/test_weaviate_integration.py`.

Phase 3 messaging instrumentation lives in `strelton.integrations.messaging_auto`: `install_messaging_instrumentation` wraps NATS publish/request, Google Pub/Sub publish, Azure Service Bus send and AWS SQS `_make_api_call` send/receive, propagating trace headers where supported. `strelton.init` installs it with the event sink and the shared import callback covers later imports. Verify with `tests/test_messaging_auto.py` and the `queues` drill.

Phase 3 orchestration instrumentation lives in `strelton.integrations.orchestration_auto`: `install_orchestration_instrumentation` wraps Airflow `BaseOperator.execute` through both legacy and `airflow.sdk.bases.operator` paths, Temporal client workflow starts/executes, Prefect `Task.__call__`/`Task.run`, and Dagster `execute_core_compute` with orchestration spans and events. `strelton.init` installs it with the event sink and late imports are covered. Verify with `tests/test_orchestration_auto.py`, `tests/test_orchestration_real.py`, `tests/test_dagster_integration.py` and the `orchestration` drill.

Kubernetes health lives in `strelton.ops.kube_health`: `summarize_pods` and `collect_kube_health` report phases, restarts, CrashLoopBackOff, ImagePullBackOff and not-ready containers; `install_kubernetes_instrumentation` wraps `CoreV1Api` pod listings to emit `kube.health` spans and `kube_health` events. Verify with `tests/test_kube_health.py` and `drillkit kube-health`.

Enterprise notifications live in `strelton.ops.notifications`: `AlertRouter` fans out to Slack, Teams, Discord and PagerDuty notifiers with severity filtering and fingerprint dedupe, and issue notifiers create GitHub, GitLab, Jira and Linear issues. Transports are injectable for tests. Verify with `tests/test_notifications.py` and `drillkit notifications`.

Real-package adapter checks are optional and skip when the client is absent. They live in `tests/test_nats_integration.py`, `test_sqs_integration.py`, `test_pubsub_integration.py`, `test_azure_servicebus_integration.py`, `test_orchestration_real.py`, `test_dagster_integration.py`, `test_weaviate_integration.py`, `test_langchain_integration.py`, `test_llamaindex_integration.py` and `test_agent_frameworks_real.py`. Run them with the client packages on `PYTHONPATH` before claiming production support for those adapters. Auto-installed wrappers keep their original function and handler, so a later explicit install with a different handler rewraps instead of silently keeping the first handler.

Stage 1 backend primitives live in `strelton.server` (issues, alerts, dashboards, traces, logs, metrics, ownership, quotas, auth, cron, status, synthetic checks, anomaly detection, SQLite storage). `strelton.plugins` discovers `strelton.plugins` entry points. Runtime/OS/device facts live in `strelton.core.contexts`; local-variable diffs and event timelines in `strelton.ops.local_diff` and `strelton.ops.timeline`.

Optional framework and test imports must stay lazy or be declared in the mypy override list. The pytest fixtures module is `strelton.qa_plugin` (not `pytest_plugin`, which the conformance path check rejects).

Run `bash tools/verify.sh` before committing. It enforces secret scanning, conformance (no comments/docstrings, `__all__`, no eager third-party imports), ruff, strict mypy and pytest.

Delivery proof: `PYTHONPATH=packages python3 tools/delivery_proof.py --seeds 100 --events 24 --mode thread --fork-check`. Nightly CI runs one million inline seeds in `.github/workflows/delivery-proof.yml`.

Benchmark gate: `PYTHONPATH=packages python3 tools/bench_gate.py --events 2000 --cold-runs 5 --workers 10`. Thresholds are in `docs/benchmarks/baseline.json`; history is `docs/benchmarks/history.jsonl` and the published page is `docs/benchmarks.md`.

Release candidate: `python3 tools/release_checklist.py --version X.Y.ZrcN --require-clean`, then dispatch `.github/workflows/release-candidate.yml`. Policy is in `docs/release/`.

Cloud control plane lives in `strelton.cloud`: US/EU regions, tenant admin tokens, project ingest keys, tenant-scoped SQLite events, idempotent ingest, retention tiers and audit. Billing, invoices and payment processing were removed by ADR `0099-remove-cloud-billing-payments.md`; do not reintroduce `strelton.cloud.billing` or `strelton.cloud.payments`. Run it with `strelton cloud serve --admin-token ... --storage strelton-cloud.db`; verify with `PYTHONPATH=packages python3 -m pytest -q tests/test_cloud_stage4.py tests/test_cloud_stage5.py`. Scope and limits are in `docs/cloud/README.md`.

SQLite persists tenants, projects and audit; tenant export/delete, retention purge and rate limiting are in the control plane; container and Kubernetes manifests are under `deploy/`. Verify the load/restart path with `PYTHONPATH=packages python3 tools/cloud_load.py --events 1000 --workers 8`.

Queue memory: large pending events are stored as raw deflate frames once the queue reaches `queue_compact_after`. Tune with `queue_encoding`, `queue_compact_min_bytes` and `queue_wait_sample_limit`, and measure with `PYTHONPATH=packages python3 tools/bench_queue_memory.py`; evidence lives in `docs/benchmarks/queue-memory.json`. Envelope batches serialize each item once and reuse the body across retries. `close()` clears the isolation scope so attachments and request context do not leak into a later `init()`.

Stage budgets, measured with `tools/bench_capture_stages.py` (`docs/benchmarks/capture-stages.json`):
the caller pays 0.089 ms p50 / 0.163 ms p99 for a realistic 3.7 KB event, and the largest slice is JSON
encoding at 0.037 ms, paid only when the queue passes `queue_compact_after=16` or the event passes
`queue_compact_min_bytes=2048`; the worker pays 0.255 ms of redaction per event (~90% of
`_finalize_event`, ~234 nodes and ~211 `_key_is_sensitive` calls), so delivery tail latency under load
is a worker-throughput problem, not a transport-queue problem, and the transport should not be tuned
for it. Redacted values are cached by their text at every length, not only above 16 characters, which
is worth 30% of `_finalize_event` when values repeat and 6% when every string is unique; the cache
must keep being cleared when the sensitive-string set is learned mid-event.

Capture fast path: disabled dedupe skips fingerprint computation entirely, and redaction dispatches exact built-in types before falling back to `Mapping`/sequence checks. The benchmark gate measures p50 capture around 0.056-0.058 ms and 18-20k events/s on this host; keep redaction corpus tests green when changing that path.

Asynchronous finalization (1.5.7): capture enqueues enriched events, and transport workers run redaction, event scrubbers, processors, `before_send` and handlers. Finalization runs once per event across retries; the transport strips the internal finalized marker before wire serialization. A scrubber or `before_send` that raises or returns a non-dict drops the event, matching 1.5.5. Processor exceptions skip that processor; handler exceptions do not drop the event. Spool and at-exit paths finalize before persisting. Hooks run on transport threads, so producer thread-locals and context variables are not available inside them; pass request context through event fields or `set_extra`. Test with `tests/test_finalization_semantics.py` and the finalizer tests in `tests/test_transport_reliability.py`.

Capture benchmark baseline: 8 transport workers on the 4-vCPU benchmark host. Sixteen workers can show unstable capture p50/p99 because finalization and sink work compete with producers; more workers are not automatically faster. The 1.5.6 Rails/Puma workload reached about 63 events/request and 10k events/s with 8 workers. Local callback/soak workloads are a different path and can be a few percent slower than 1.5.5 because one finalizer serializes callbacks; do not claim universal throughput gains.

## Invariants that intentionally live here, not in the source

Arena harness (`benchmarks/arena/`): the collector sets `TCP_NODELAY` on every accepted socket in `_Server.get_request` because it writes the response as headers then body; with Nagle on, the second small write waits for the client's delayed ACK and every keep-alive request costs 40 ms, which section E would report as the SDK's cost (it read as rollbar 49.99 ms instead of 8.69). `tests/test_arena_collector_latency.py` pins it (keep-alive p50 under 10 ms); if that test starts failing, fix the collector before believing any delivery number in `.agent/SCORES.md`. Section E runs one delivery mode per SDK, plus strelton twice: `ARENA_SDK_MODE` reaches `strelton.init(mode=...)` through `options["mode"]`, so the `(inline)` rows measure redaction, serialization and the POST on the caller thread while the plain rows measure the worker handoff only. Do not compare those rows to each other as if they were the same path.

Delivery never blocks a green hub by accident. When a runtime turns threads green but leaves sockets blocking (`eventlet.monkey_patch(thread=True)` without `socket=True`, or gevent's `patch_thread()` alone), the worker is a greenlet and a POST would stall the whole process: measured at 423.6 ms against a collector answering in 400 ms. `runtime/green.py:blocking_runner()` therefore returns `eventlet.tpool.execute` / `get_hub().threadpool.apply`, resolved once in `Transport._start_workers` into `self._off_hub`, and the two calls that can block go through `_off_hub_call` - `_exchange` for the reused connection and `_urlopen` for the urllib fallback. Enter `_suppress_http_requests()` *inside* an offloaded callable, never around it: it sets a ContextVar and a real thread starts with a fresh context, so wrapping from the caller would trace the SDK's own POST. `stats()['green_off_hub_delivery']` reports which path was taken, and the seam is a direct call on an unpatched interpreter, so the arena's A/D/E numbers are unaffected.

Section H compares *integrations*, so an adapter must configure the same client its integration reports through. Two did not, and H read that as "the SDK emits nothing" for months: bugsnag needs `auto_notify=True` (its flask hook reports through `auto_notify_exc_info`, while explicit `notify()` works either way, so A/B/E looked healthy) and its flush lives on `bugsnag.legacy.default_client`, not on the `Client` class; honeybadger's `FlaskHoneybadger` notifies the module-level `honeybadger.honeybadger` singleton and re-configures it from `app.config["HONEYBADGER_*"]`, so a private `Honeybadger()` instance configures a client nothing reports through. Each decoder must also map its own payload into the four keys the table reads (`url`, `method`, `headers`, `query_string`); passing a payload through untouched scores a cell 0 when the SDK keeps the value somewhere else (bugsnag's `metaData.request`, honeybadger's `cgi_data`). A spec's `http_env` is merged into the app environment for the http scenario only, which is how ddtrace gets `DD_TRACE_PARTIAL_FLUSH_ENABLED` without changing what A, E and F measure; `spawn_app` takes `extra_env` as its fifth positional argument, so pass the merged dict there rather than alongside it (a keyword there raises `TypeError` inside the run and blanks the whole H table). A partial run (`run.py <one sdk>`) merges the stored `SCORES.json.gz` under the new measurements and re-sorts into `SDK_SPECS` order, so it updates only its own rows; with no arguments `main()` now runs all nine, because it used to run two and a partial table could pass for a full one. Section G measures a local SDK's import with the same `PYTHONPATH` its scenarios use, which is why strelton's `import ms` cell stopped reading `n/a`.

Events captured after `close()` stay visible. `_facade` sets `_CLOSED` when `close()` tears down a live state and clears it in `init()`; the five capture entry points (`capture_exception`, `capture_message`, `capture_event`, `capture_feedback`, `capture_replay_event`) bail on `_state is None`, so each one records `telemetry.TELEMETRY.drop("after_shutdown")` first and `stats()` without a state reports `generated`/`dropped`/`accounted` from that count plus `post_shutdown`. Without this, a capture after shutdown returned `None`, delivered nothing, and left every counter at zero, which reads as "nothing happened" in exactly the situation (a fixture closed the SDK, code under test still reported) where a user needs the number. Do not make the drop silent again, and do not raise from those entry points: an SDK that throws from `capture_*` breaks the app it is supposed to observe.


`stats()` has one shape in every phase. Before `init()` the report comes from `transport.empty_stats()` - a dry-run `Transport` serialized to zeros, cached once - so `stats()['failed']` and `stats()['memory']` answer instead of raising, with `health` set to `uninitialized`. A live session returns `Transport.stats()`; after `close()` the kept report is returned with `final: True`. `post_shutdown` exists only outside a live session. Never go back to a hand-written zeros dict: it drifts from the live keys, and the first read a health endpoint makes is before `init()`.
`tools/conformance.py` rejects comment tokens and docstrings everywhere in the tree, so the reasons behind non-obvious code live in this file. If you add a mechanism whose correctness depends on a fact a reader cannot see, write the fact here in the same commit.

`Transport.stats()` gains facade-owned sections through `attach_replay(source)`, which is how `stats()["replay"]` appears without the transport importing the recorder; `empty_stats()` therefore has the same key (`None` from a bare transport, a dict from a live one). `ReplayRecorder.stats()` is the source of truth for replay drops: `replay_max_events` discards overflow rather than queueing it, and nothing else counts it.

`ignore_errors` entry shapes are decided by punctuation, not by a prefix: `type:`/`module:`/`message:` are explicit, a bare entry containing `*` or `?` is a glob (matched against the type name and the message, case-insensitively, via `ErrorFilter.globs`), a bare entry containing `.` is a module prefix, and anything else is an exact type name. `module:` matching reads `event['frames']`, so an exception object passed to `capture_exception` with no traceback has no frames and never matches a module pattern.

The `strelton` logger carries a `NullHandler` unless `init(debug=True)` (see `debug_logger` in `core/config.py`), so every SDK warning is invisible to a user who has not configured logging - that is the usual library contract, but it means a warning is not a substitute for a value in `stats()` or a flush report. Shutdown losses are reported in both: `drop_reasons["shutdown_drop"]` plus one warning from `Transport.close` when the events were not preserved on disk.

`flush_report()['ok']` means `pending == 0` (queued + in flight + spool) and lossless, not "everything reached the collector", so an intentional `before_send` drop yields `ok: true` with `delivered: 0`. That is why the report carries `filtered` next to `dropped`/`rejected`: without it the row was indistinguishable from a silent bug. Verified honest for a slow endpoint (deadline hit -> `ok: false, timed_out: true`), a dead endpoint with and without `queue_dir`, and a collector answering 500; `tests/test_flush_honesty.py` pins all of those.

A user hook that misbehaves must say so once. `before_send`, `before_send_transaction` and `event_scrubber` are called with `(event, hint)` through `_run_hook`; a hook that raises, or returns something that is neither a dict nor `None`, marks the event `_dropped` and bumps `get_telemetry()["drops"][<hook>]`, and that used to be the whole story - no log, `health: healthy`, `filtered` climbing, which is indistinguishable from an intentional `return None`. The commonest cause is a one-argument hook (`def hook(event)`), so the warning names the exception. `_warn_hook_failure` keeps one message per hook per session (`_State.warned_hooks`), matching the `handler` warning.

`health` is a current-state signal; the counters behind it are cumulative. It used to be computed from `dropped`/`failed`/`queue_rejected`/`spool_events`, which never decrease, so one lost event pinned a long-lived process at `degraded` forever and a monitor keyed on it stayed firing. `_issues_since_success` now counts issues (every `_record_drop`, every `Transport.reject`, every failed delivery) and is reset to zero in the `_deliver_batch` branch where a batch fully succeeds, so `health` clears when delivery works again while `failed`/`dropped` keep the audit trail. Corrupt spool records keep `health` degraded with reason `storage_issues` because they are not transient.

`init()` options are an allowlist that mirrors `Config`, and the two drift silently. `_KNOWN_INIT_OPTIONS` decides what is accepted; anything else only logs `unknown option` and is dropped, so a user who passes `control_flow="capture"` or `ignore_errors=(...)` gets the default behaviour and a warning they probably never see. Options reach `Config` by translation into `STRELTON_*` env vars (`_INIT_OPTION_ENV`, plus the inline tuple list near `Config.from_environment`), so a new option needs the name in the allowlist **and** an env mapping, with tuples joined by commas. `tests/test_init_options.py::test_every_config_field_is_accepted_by_init` fails on a `Config` field that is neither accepted nor listed in `_ENV_ONLY`; add new fields to one of the two.

A close that could not finish must say so in `stats()`, not only in the return value. `Transport.close` returns early when a delivery thread is still alive at the deadline (`shutdown_incomplete`, `memory_only`, `durable: false`, `lossless: false`, `stopped: false`) and deliberately does not record `shutdown_drop`, because nothing was discarded by the SDK. The facade therefore merges those outcome keys into `_FINAL_STATS`, so a shutdown audit that only reads `stats()` after the close sees `shutdown_incomplete` and `memory_only` instead of a tidy report with `dropped: 0`. Keep the merge list in step with the keys `Transport.close` sets.

A user sink that raises must not be silent, and `dry_run` must count like the queue. `_finalize` calls `handler=` inside its own `try`, so a raising handler used to be counted as delivered: `stats()` reported `delivered: 3, health: healthy` while the sink had failed three times and nothing was logged. Now the first failure logs one `strelton` warning naming the exception (`_State.handler_errors` keeps later ones from repeating), and in `dry_run` - where the handler is the only sink - the event is marked `_dropped`. The `dry_run` branch of `Transport.capture` mirrors the queue: `_admitted` at capture, `_filtered` for finalize drops, `_sent` for survivors, so `generated == admitted + queue_rejected` and `accounted == sent + dropped + rejected + filtered + pending` both hold. Do not decrement `_generated` for a finalize drop: that hides a `before_send` rejection from `filtered` and breaks `send_balanced`.

Lazy HTTP stack (`observability/tracing.py`, `observability/transport.py`): `http.client`, `ssl` and `urllib.request` cost about 31 ms together at startup and are needed only to send, so no module imports them eagerly. `_patch_http_client` resolves the module through `sys.modules` because it also runs from an import callback, where the parent package has not bound its `client` attribute yet. The patch lock is reentrant on purpose: patching imports `http.client`, whose import callback patches again on the same thread while the lock is held. `instrument_http` skips the eager import when tracing is off and patches from the callback instead, so an app that imports `http.client` later is instrumented the same way it was before. The callback is invoked without arguments; only an explicit call resets the patched set.

Redaction (`core/redaction.py`): the module is 27 ms of import on this host, so nothing on the init path imports it. `_facade._LazyRedactor` and `core.breadcrumbs._redactor_instance` build the redactor on first use, which is why `init` leaves `strelton.core.redaction` out of `sys.modules` and `tests/test_redaction_warm.py` asserts exactly that in a fresh process. The structural-secret alternation is about 12 ms of compile and is paid once by the first delivery, on the worker rather than on the thread that captured; `warm_structural_secret` (in `__all__` because tests call it) is now opt-in and `init` no longer calls it, so do not add a module-scope `from .core.redaction import ...` to anything `init` imports - that re-adds the 27 ms to startup. The candidate-value cache must be cleared when the sensitive-string set is learned after a first pass, or entries cached without that knowledge would be served again. The `?key=` rule is scoped to URLs because a query parameter named `key` is a credential while a bare `key=` in prose is an ordinary word. A sensitive key is only reason to redact when the walker can see it as a key: a `Mapping` does, and since D133 so does a two-element list/tuple whose first element is a `str` (`list(headers.items())`, a JSON pair array), because a value like `zzz-secret` matches no provider pattern and would otherwise ship as-is. Keep the pair branch in `_collect_sensitive` in step with the walker - it is what scrubs the same secret out of the event's message body. Masked SQL statements carry their bind parameters, so `?` placeholders stay consistent with the parameter list.

Capture budget (`core/stack.py`): a frame shows at most 25 locals as one-line values; walking a 100-item list per frame buys nothing a debugger shows and costs about 35 us. A single plain string argument is passed straight to the message path instead of being walked, which halves the type/message cost on the hot path.

Delivery (`observability/transport.py`): failures where no HTTP exchange completed are not retried milliseconds later; the event is spooled, so delivery is deferred rather than lost. Gzip level 6 costs half the CPU of level 9 and lands within 0.1% of its output size on envelope payloads, so nothing above 1 MiB buys a better ratio. `close()` that follows a flush which already gave up with nothing delivered shuts down instead of spending the budget twice: the events are on disk. The idle worker releases its batch each round because the worker blocks between batches, and otherwise every idle worker pins `workers x batch_size` events of user data. The spool handoff queue carries a `None` sentinel to stop the writer, which is why its element type is optional.

Init options (`_facade._validate_init_options`): the boundary owns the enumerable options (`mode`,
`queue_policy`, `wire_format`, `wire_version`, `queue_encoding`) and the `envelope_type` media prefix,
because a bad value that reaches `TransportConfig` raises there and non-strict `init` swallows it into
"SDK disabled" with a single log line. Value problems raise `ValueError`, type problems `TypeError`.
`TransportConfig.wire_version` is typed `str | int` and normalised to a string in `__post_init__`,
since the send path compares against `"1"`/`"2"` and an int used to disable the SDK.

Lazy re-exports (`ai/__init__.py`, `ops/__init__.py`, `observability/__init__.py`): every export resolves through `__getattr__` so that importing one module does not drag in the rest; `init` imports five of the AI modules and the other seven cost about 10 ms that a non-AI process never uses. `observability` re-exports `remote_profile` through the same mechanism because its 2.2 ms of module was on every init and only a remote-profiling build ever touches it; `session_replay` stays eagerly imported by the facade, which constructs a `ReplayRecorder` at init. `ops` stays lazy because `init` imports `kube_health` to register its import hook, and an eager `__init__` there would pull the notifier stack (and with it `urllib.request`, `http.client`, `ssl`) into every process that never sends an alert.

Test-suite coupling (`tests/`): two process-global objects make order matter. A `ContextVar` reset only applies to the context that set it, so `Span.finish()` on another thread cannot unbind the span from the thread that started it - `tests/test_stage1_hardening.py` starts its in-flight span with `bind=False` for exactly that reason, because a bound one stayed current for the rest of the session and made every later "outside a span" assertion fail. Django's settings object is global and configurable once, so a test that calls `settings.configure` owns the configuration every later django test inherits: configure it completely (`DEBUG`, `ALLOWED_HOSTS`, `SECRET_KEY`) and never assume the values you wanted are the ones already there - `tests/test_framework_error_conformance.py::_django_ready` re-asserts `DEBUG`, `ALLOWED_HOSTS` and `ROOT_URLCONF` after setup, which is what an earlier `DEBUG=True` without a URLconf broke.

WSGI route stamping (`integrations/web.py`, `integrations/frameworks.py`): the middleware builds the request event before dispatch, so a framework that resolves its view during dispatch must write the rule into a place the middleware reads on the way out. The contract is `environ["strelton.route"]` (`_route_from_environ`), and django WSGI stamps it from `BaseHandler.get_response`, django ASGI from `BaseHandler.get_response_async` into `request.scope["strelton.route"]` (`_route_from_scope`), falcon from a middleware component that copies `request.uri_template`, pyramid from its tween. CherryPy is the exception that needs `_ROUTE_OVERRIDE`: it hands the view a *copy* of the environ, so an environ stamp never reaches the middleware. The context variable is reset at the top of `WSGIMiddleware.__call__` and restored in its `finally`, so a thread that serves a request without a stamp cannot inherit the previous request's rule. `_AUTO_MIDDLEWARE` in `frameworks_auto` is a `WeakKeyDictionary` rather than an attribute because falcon's `App` declares `__slots__`.

Tornado routing (`integrations/frameworks.py`): frameworks that hand over a parsed mapping (blacksheep) must not leak values, and the tornado rule matcher is matched against the request path before its pattern is turned into a route template, because an unmatched rule would produce a template for a different handler.

Error-path tail latency (`benchmarks/arena/run.py --error-path`): five rounds, each in a fresh process, 300 failed Flask requests through the test client with the arena collector as the sink, no-SDK baseline first. Percentiles are the median across rounds, `added p99` is the gap to the baseline, `delivered` counts one warm-up error plus every request. The child silences Flask's own request logging so the row is SDK overhead: with logging on, both SDKs pay about 0.4 ms per request to format a traceback to stderr. Measured 2026-12-27 on 9d93d7f9 (4 cores, CPython 3.13): none 0.16/0.30/0.50, strelton 0.53/0.86/1.03, sentry 2.69/3.23/3.74 ms at p50/p95/p99, both delivering 301/301. The owner's brief still lists strelton added p99 Flask 23.7 ms against sentry 4.2 ms; that row predates the transport fixes (their audit finding A5) and does not reproduce. Their harness leaves Flask logging on and writes every envelope to disk with fsync, so re-measure with `--error-path` before quoting either number. Do not compare rows across harnesses.

Request-event coverage (`benchmarks/arena/run.py --request-events`): every framework in `frameworks_auto.INSTALLERS` must emit one `type: request` event on a successful GET and name the matched rule. Installing only an error hook is not enough - the framework's own dispatch entry has to be wrapped (`WSGIMiddleware` for WSGI apps, `ASGIMiddleware` for ASGI apps, `tornado_middleware` over `RequestHandler._execute` for tornado, the native middleware for aiohttp and sanic). Tornado's hooks are class-level, so a handler the user decorated with `tornado_middleware` and the auto wrapper both run: the request object carries `_strelton_request_event` so the second one only calls through.
