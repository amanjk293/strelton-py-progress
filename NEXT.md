# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.
All nine targets now run; newrelic is skipped with a stated reason (DECISIONS D35).

## Housekeeping
- Push with the token from `/workspace/project/.env` per invocation:
  `set -a && . /workspace/project/.env && set +a && git -c credential.helper= push \
   "https://x-access-token:${GITHUB_TOKEN}@github.com/amanjk293/strelton-py-progress.git" HEAD:refs/heads/<branch>`
- Keep the heartbeat conversation running; `tail .agent/PIPELINE.log` should show `sandbox=RUNNING`.

## Brief gaps (from `REMAINING.md`, the audit of `improvements.txt`)
A. ~~**eventlet**~~ DONE (D94): `runtime/green.py` detects the patch, separates safe from unsafe,
   warns once, and reports through `stats()` and `doctor`. Found and fixed a real `stats()`
   `AttributeError` under eventlet. **A2 (open):** route the worker through `eventlet.tpool` /
   `gevent` threadpool so the unsafe case delivers without stalling the hub; needs a greenlet
   adapter with a `close()` that cannot hang.
B. ~~**P2 byte ceiling**~~ DONE (D96): `queue_max_bytes` encodes at admission when set, so
   `len(payload)` is exact; the guard spills to disk (`_spool_event`) instead of the in-memory
   handoff queue, and `stats()` reports `queue_max_bytes`, `queued_bytes`,
   `queued_bytes_overflow`, `event_json_bytes`. Tests in `tests/test_queue_bytes.py`.
C. ~~**asyncio loops created after `init()`**~~ DONE (D95): `install` wraps both
   `asyncio.events.new_event_loop` and `asyncio.new_event_loop`, uninstall restores them, and each
   late loop keeps its own previous handler in a weak map. Remaining limit, documented: a loop
   already running in another thread before `init`.
D. ~~**dedupe on by default?**~~ DECIDED (D97): stays off. Measured across the field with
   `benchmarks/arena/dedupe.py`: sentry, rollbar, bugsnag, honeybadger and strelton each deliver
   120/120 identical repeats; `dedupe_window=1.0` delivers 1/120. Evidence in
   `docs/benchmarks/dedupe-defaults.json`.
E. ~~**p99 tail (P0)**~~ PROFILED (D98): `tools/bench_capture_stages.py` ->
   `docs/benchmarks/capture-stages.json`. Caller path is 0.041 ms p50 / 0.110 p99 with no stage
   above a quarter of it; the worker pays 0.360 ms of redaction per event (92% of `_finalize_event`,
   ~234 nodes and ~211 `_key_is_sensitive` calls), which caps one worker near 2,700 events/s and is
   what turns a slow receiver into a p99 tail. Transport untouched, per the evidence.
E2. **Redaction throughput** — FIRST CUT DONE (D100): the per-call profile showed the cost is the
   `_string_value` funnel (~1.35 us per string, ~30 substring tests and several regex attempts), and
   `_string` only cached values of 16+ characters, so short identifiers re-ran it forever.
   `_string` now consults `_value_cache` at every length. Measured: `_finalize_event` p50
   0.3647 -> 0.2553 ms, p99 0.5462 -> 0.4268 ms on repeating values; 1.93 -> 1.81 ms (6%) when every
   string is unique. Differential run 4,428 strings x 2 policies, 0 differences; gate 878 passed.
E2b. **Prose prefilter** (optional, only worth it for unique short prose): a string of letters and
   spaces under 32 characters that contains none of `private, eyj, bearer, basic, akia, asia, xox,
   aiza, atbb, SK` (plus case-sensitive `SK`) cannot be touched by any rule - the digit rules need
   digits, the URL/query/SQL/CLI rules need punctuation, the base64 rule needs 32+ characters, and
   every keyword rule needs one of those anchors. Audit is done; the remaining risk is a missed
   provider pattern, so it needs the same differential harness as D100 before it ships. Skipped for
   now because the cache already covers the repeating case.
E3. ~~**Loose end**~~ RESOLVED (same sitings as D98): `stats()['queue_depth']` is `_queue.qsize()`,
   and the encoder's compact path does fire past `queue_compact_after=16`. The flat capture p50 was
   an artifact: that session carried no breadcrumbs, so the ~700 B event never passed
   `queue_compact_min_bytes=2048`. Instrumenting the encoder showed 500/500 byte payloads for a
   3.7 KB event at depth 20-40 and 489/500 at depth 5 (the loop itself pushes depth past 16).
F. ~~**invalid option values**~~ DONE (D99): `_validate_init_options` owns the enumerable options
   (`mode`, `queue_policy`, `wire_format`, `wire_version`, `queue_encoding`) and the
   `envelope_type` prefix, so a bad value raises `ValueError` naming the option instead of letting
   the transport raise into the fail-open handler and quietly disabling the SDK. `wire_version=1`
   works. Tests in `tests/test_init_option_values.py`, gate 876 passed / 85 skipped.

F. ~~**suite order-dependence / flakiness**~~ MEASURED AND FIXED (D105). Four full runs: `.venv` file
   order twice 945/44 identical, `.venv` reverse order 5 failed then 0, thin gate env randomized
   (seed 20261223) 2 failed then 0. Two test-side coupling bugs (a span bound in the main thread and
   finished on a worker stayed current for 824 later tests; `test_django_orm_real` owned django's
   one-shot settings with `DEBUG=True` and no URLconf) plus two missing-dep hard-fails that skipped
   instead. Invariants in `AGENTS.md`, method in `docs/guides/test-suite.md`. When touching fixtures
   that mutate process globals (django settings, contextvars, `sys.excepthook`, sinks), rerun
   `pytest $(ls -r tests/test_*.py)` and one `pytest-randomly` seed.

G. ~~**G subsystem redesign**~~ PRICED AND CLOSED (D107). First event = 22 spawn + 2.9 import + 75-78
   init + 31-32 first POST. The batch window is exonerated (`BATCH_WINDOW=0` 31.4 ms against 31.5
   default), a lazy-urllib/lazy-ssl `_http_stack` prototype was inside noise and was reverted, and the
   init bill is 50 ms stdlib / 25 ms our code with everything except `sqlite3`/`diskqueue` needed before
   the first POST. The one remaining attempt was made and **falsified** (D108): lazy `runtime/__init__`
   gave 3.4 ms and adding lazy `diskqueue` gave nothing, both reverted against the 8 ms bar. The eight
   `_init_impl` auto-instrumentations stay because their import hooks must exist before user libraries
   load. **G is closed: do not reopen without new information.**

## Gap queue (user harm order)
0. ~~Auto-instrumentation audit~~ DONE (D112 + D113): all 16 installed `frameworks_auto` roots probed;
   seven were failing on `partially initialized module`, fixed, and eight frameworks (flask, fastapi,
   starlette, quart, litestar, falcon, blacksheep, sanic) now have a subprocess zero-config guard.
1. ~~First-capture cost~~ CLOSED (D124): the redaction import is already on the transport worker, not the
   capturing thread (0.29-0.36 ms first capture, pinned by a subprocess test). Only `dry_run` (the bench
   gate's cold sample) and `mode="inline"` finalize on the caller, and warming them from init is either
   synthetic or lost against inline's synchronous POST. Do not reopen without a real user report.
2. ~~`*_auto` families never exercised~~ DONE (D114 + D119): every integration family has a real library
   installed in `/tmp/da` and passing, including airflow 3, dagster, weaviate 4.25, crewai, autogen-agentchat and
   semantic-kernel. D119 found airflow's deprecated patch path logging a warning on every init.
   Live servers (D121/D122): all six are up in docker on default ports - redis 7, postgres 16, mongo 7, mysql 8.4,
   rabbitmq 3 and kafka 3.7 (KRaft). Real suite 15 passed / 1 skipped on 3.13; the skip is kafka, whose client
   cannot import on 3.13 (upstream), and it passes on `/tmp/da312` (3.12 + kafka-python 3.0.13).
   The arena is not affected by them (its runs are per-SDK venvs with a local collector), and the 15:53
   nine-target rerun of D123 confirmed that: every cell inside the established band.
   Next real-backend work: impossible to run the apps' db/queue paths inside arena scenarios without changing what
   the arena measures, so treat the real-backend suite as its own axis rather than an arena input.
3. ~~agent framework late-handler audit~~ DONE (D115): handlers accumulate, exceptions are suppressed, and
   repeated init no longer multiplies delivery.
4. ~~other handler-carrying installers~~ DONE: messaging/orchestration (D116), celery + data_apps (D117). Audit
   closed; `web.py` handlers are per-instance and already suppress, span/http sinks stay single-slot by design.
   Registry lifetime settled in D118: process-long on purpose (init re-registers its sink before the patched
   guard, so old wrappers revive; clearing would mute them and drop user callbacks).
5. ~~handler registries never cleared~~ DECIDED (D118): process-lifetime is correct, `clear()` kept and covered by
   `tests/test_integration_handlers.py`. Revisit only if a reset/uninstall API is added for patched classes.

1. ~~H — extra `type: request` event per HTTP request~~ DONE (e03824e7).
2. ~~Phase 2 — wire rollbar, bugsnag, honeybadger, elastic, ddtrace, otel into the report~~ DONE:
   all seven decoded, 97 unique events each. newrelic parked as skipped.
3. ~~Warning capture visibility~~ DONE: section A2 (coverage by category) shows strelton
   and sentry 6/6 on `warning` and every competitor 0/6 — they ship only `'UserWarning'`.
   Coverage no longer counts a type-only message as a capture.
4. ~~H breadth~~ DONE (D41): section H2 drives flask, starlette, fastapi and django.
   It found three real defects — ASGI capture had no url/query_string, django only
   captured when the app was built through `get_wsgi_application()`, and the django
   factory emitted the duplicate request event (missing `auto=True`). All fixed; H2
   now shows one `ValueError` per framework with url/method/headers/query, exit 0.
5. ~~Rollbar/bugsnag cause chains~~ DONE: it was our decoder, not them. Rollbar needs
   `body.trace_chain`, bugsnag needs `exceptions[0]`. Both now score 6/6 on `chained` and
   91/97 overall (warnings are their only miss). DECISIONS D37.
6. ~~F reliability~~ DONE: section F scores recover/500/429/garbage/closed. Strelton is
   the only target that both delivers after a transient failure and never exits non-zero
   (ddtrace also recovers; honeybadger exits 1).
7. ~~Strelton retry budget~~ DONE (D52): `retry_window` (2 s) bounds how long a flush waits on
   a refusing collector. F: server_error 10.18 s -> 3.08 s, rate_limit 11.49 s -> 3.21 s, and
   we are still the only target that both recovers and exits 0.
8. ~~G setup cost~~ DONE (D40): section G scores cold import, spawn→first event, spawn→exit,
   own MB, deps MB and dist count. Strelton first on import and footprint, second on process.
9. ~~Wire-size shape~~ DONE (D50): it was gzip level 1 against sentry's 9. 34.3 KB -> 20.8 KB
   for the same 97 events; section A now separates compressed bytes from json bytes. The
   remaining gap to elastic (18.7 KB, 91/97 captured) is source context + locals, which
   elastic does not send at all.

10. ~~capture p99 tail~~ DONE (D56): `tools/bench_gate` was red on its own baseline (p99 9.9 ms).
    The spike was the lazily-compiled structural-secret regex compiling inside a worker while the
    app captured. `init()` now warms it on a daemon thread; gate is green (p99 0.213, p99.9 0.241).

11. ~~bottle/cherrypy/falcon/pyramid parity~~ DONE (D42): installed all four, H2 covers eight
    frameworks, and the probe found a bigger defect than expected — `exception.values` was
    ordered main-first, the reverse of Sentry's contract, so every Sentry-compatible consumer
    showed the *cause* as the primary error. Fixed, plus cherrypy's mount-relative path/url.
11. ~~aiohttp/tornado parity~~ DONE (D43): real-socket probes; both reported no url (yarl.URL,
    and tornado's host/path-only request), and aiohttp shipped an ungated `type: request`
    event because `frameworks._finish` ignored `_should_emit` — the same defect D41 fixed for
    django was still live on aiohttp, sanic, blacksheep, robyn and reflex.
12. ~~quart/litestar parity~~ DONE (D44): H2 is twelve frameworks wide. quart was already
    clean; litestar's `after_exception` hook passed method/path only, so it now builds the
    whole request from the ASGI scope. Grouping gap found at the same time: fastapi,
    starlette, litestar and tornado named transactions with the raw path — all fixed.
13. ~~sanic parity~~ DONE (D45): first framework to pass its first probe — the D43 gate fix
    had already removed its duplicate request event. H2 is thirteen wide.
14. ~~blacksheep parity~~ DONE (D46): unredacted query mapping (a client-secret leak),
    byte-pair headers and raw-path transactions, all fixed. H2 is fourteen wide.
15. ~~privacy table could not fail~~ DONE (D47): H2 `secret` column + leak_control.py
    negative control; section C scans request/contexts. The scan is a literal grep, so
    base64/hashed leaks would still pass — a deliberate limit, recorded in D47.
16. ~~celery trace continuity~~ DONE (D48): apply_async/send_task now inject traceparent/b3/
    baggage, late-registered tasks are covered via task_prerun/postrun signals, and an owner
    map stops double reporting. Tests use celery's memory broker, no mocks.
17. ~~sqlalchemy spans~~ DONE (D49): dialect naming (no more "SELECT None"), failed queries
    now emit error spans, timing moved off the shared dict onto the execution context.
18. **Partly done (D55)**:
    - ~~otel_bridge~~ DONE: probing it against opentelemetry-sdk found four defects in the
      tracer hand-off (timing, kind, trace id, and a silent total drop). Fixed, 18 tests in
      `tests/test_otel_bridge_export.py`.
    - ~~data_apps~~ decorators covered by `tests/test_data_apps_decorators.py` (sync/async,
      error, spans). None of streamlit/gradio/dash/panel is installed here, so a live probe
      still needs those four packages.
    - ~~hug, robyn, reflex~~ DONE (D109): all three install on 3.13 and both hug and robyn auto
      installers were dead code - hug's patch was undone by hug's own import and recursed, robyn's
      imported a module that no longer exists. Fixed, six conformance tests added.
    - ~~`verify`~~ DONE: covered by `tests/test_verify.py` (7 tests: stages, framework stage, bad DSN,
      unsupported framework, CLI JSON + exit code) and probed live - `strelton verify --dsn ...` prints
      eight stages and exits 1 when transport cannot deliver.
    - ~~live streamlit/gradio/dash/panel~~ DONE (D111): all four ran as real servers (streamlit through
      its AppTest script runner) and all four captured nothing before the fix - decorators only ever
      emitted to a caller-supplied handler and their span had no transaction. Fixed, three delivery tests
      added. Probe queue from item 18 is now empty.
19. ~~capture CPU: redaction walk, safe_value probes, exception message~~ DONE (D57, D58):
    redaction collected sensitive values with a full extra traversal before every walk, and
    `safe_value` probed eleven base classes per dict/list/unknown node. Both ran on the capture
    thread (the snapshot sanitises every frame's `f_locals` because the default profile allows
    locals), which is what section E's unique scenario measures. Gate capture p50 0.130 -> 0.091,
    p99 0.213 -> 0.154; arena repeat 0.305 -> 0.277 ms, unique 0.218 -> 0.199 ms. Remaining
    unique gap to otel/ddtrace (0.199 vs 0.164) is locals + source context, which they do not send.
20. ~~import cost~~ DONE (D59): `import strelton` 11.8 -> 5.1 ms by dropping pathlib from
    `__init__`/release detection and making `ops.remote_config` type-only in `_facade`.
    Confirmed in the arena at 9a9e8a58: section G `import ms` 13 -> 6, `first event ms`
    142 -> 136, `process ms` 161 -> 154, with E and A unchanged. Init itself did not move
    (D60: pre-importing the heavy subtrees on a thread is *slower* — do not retry it).
20b. ~~unique-scenario gap~~ DONE (D63, D64): it was never the SDK's bookkeeping — it was
    walking the captured frames' own containers (a 100-item list costs ~35 us). Captured locals
    now cap containers at 25 items with a truncation marker. Arena: repeat 0.277 -> 0.202 ms
    (4628 ev/s), unique 0.200 -> 0.127 ms (7231 ev/s). Both scenarios now lead the field
    (otel/ddtrace 0.408 / 0.164). Remaining E work would be chasing p99 tails, not p50.
21. **Init is ~112 ms and is now the biggest number in section G** (first event 138 ms vs
    bugsnag 83). It is all module loading: transport 26 (http.client 13), breadcrumbs 22
    (redaction 19 with ~6.5 ms of regex compiles), config 10, logging 9, dataclasses 6,
    inspect 5.5, runtime.process 5.

    D65 killed the last relocation idea: moving the HTTP stack to the worker thread improved the
    gate's init p50 by 14 ms but *cost* 6 ms on section G's first event (A/B medians 140.4 eager
    vs 146.7 lazy, 5 runs each), because the arena captures immediately after init and the
    background import then only competes for the GIL. Thread warm-ups of init's imports are dead
    ends (D60, D65) — the remaining work is subtraction from the import graph:
      1. `runtime.process` (5 ms) — what does init actually need from it, and can the facts be
         gathered once and cached while the module loads lazily?
      2. `dataclasses` (6 ms import plus ~48 decorations) — convert the init-path classes
         (config, scopes) to plain classes with explicit `__init__`.
      3. redaction's compiles (6.5 ms) — only if the table can be made cheaper (fewer
         alternations, cheaper flags) rather than moved.

    Investigated 2026-12-24 and all three are dead ends at the sizes involved:
      - `runtime.process` is 111 lines of cheap stdlib, imported by `core.config` for
        `process_identity`; config needs it before the first event, so it cannot move.
      - `dataclasses` on the init path is only 10 classes and its 6.3 ms is almost entirely
        `inspect` (5.5 ms), which `tracing` imports directly anyway. Removing dataclasses buys
        ~0.8 ms for rewriting 10 frozen/field classes.
      - `transport`'s `urllib.request` is the `reuse_connections=False` / proxy fallback, so it
        is needed at import; it also only costs ~1.4 ms once `http.client` is already imported.
    Conclusion: **init is at its structural floor (~112 ms)**. Beating bugsnag's 83 ms needs a
    product decision, not a micro-optimisation: e.g. `init()` returning before instrumentation
    finishes, or a slim "capture-only" facade that defers tracing/diskqueue (10 ms combined)
    until those features are actually used. Parked pending that call.
22b. **D: cut the remaining allocator high-water (2.57 MB rss delta per 300 events vs sentry 0.62).**
    Done already: idle workers no longer pin their last sent batch (4.28 -> 2.57 MB, D68). What is
    left is feature-insensitive — source context, locals and breadcrumbs each move it by <0.3 MB —
    so the next suspects are the JSON encode of ~2.3 kB per event (64 per batch, 150 kB strings)
    and the traceback/dict building itself. Method that worked: count retained event dicts with a
    strict predicate over `gc.get_objects()`, then bisect with an init option (batch_size=1 is what
    exposed the worker retention). Do not trust `gc.get_referrers` alone; it pollutes the heap.
    Attributable with the knob test: rss delta follows `batch_size` (64 -> 3.55 MB, 16 -> 0.96,
    1 -> 0.32) and `max_queue` (64/16 -> 0.88), so what is left is the live batch, i.e. events
    queued as dicts while a batch forms. Serializing at enqueue would shrink it (`queue_encoding`
    already does that above `queue_compact_after`) but moves JSON cost into the capture path, and
    E is the strongest column — do not trade E for D without checking both. Quick loop:
    `tests/_retention_probe.py` prints retained count in ~1 s. D69 landed the free half of it
    (workers 4 -> 1, D 2.57 -> 0.85). What remains is the live batch: 32 -> 1.4 MB, 16 -> 0.5,
    and A pays for it (25.3x, 20.1x). Shrinking further means making a queued dict cheaper —
    build the batch from the compacted queue bytes and decode only at finalize — and it has to
    leave A and E untouched; measure both before believing it.
30. Cycle close-out, 2026-12-24 14:40. Two columns are still lost and both are parked with
    measurements behind them: D (0.84 MB against sentry 0.62 — the floor for a design that batches
    64 events is `batch_size x event size`, and going lower costs A's ratio, D68/D69) and G first
    event (137 ms against bugsnag 83 — init is 117 ms of module imports; the only lever left is
    deferring transport/ssl and the 127 regex compiles, which moves cost into the first delivery,
    D65). Everything else is won on three consecutive runs. Good next steps, in order: keep the
    three-run rerun before any claim; try cherrypy route templates only if a rule table turns out to
    be reachable; revisit G only with a design that makes init lazy *and* proves the first event is
    not slower.
31. D71 closed the G startup question: `http.client` + `ssl` no longer load at init (the import hook
    patches them when they arrive), `ops/__init__` is lazy, and the arena G row did not move (136 ms)
    because first-event includes the POST. The remaining 136 is ~20 ms interpreter + 5 import +
    ~90 ms of capture-side modules + ~24-31 ms of stdlib for the request. Anything further means
    making redaction/breadcrumb compilation lazy, which the first capture then pays — do not chase
    it without a design that keeps E at 0.19 ms.
32. D72 closed cherrypy: there is no rule table at error time (`request.handler` is `None`), but a
    `before_handler` tool sees the callable and the segments it was handed, so the template is
    rebuilt from the callable's positional parameters. Every framework now reports a template in H2.
33. D73 closed the D question with arithmetic instead of a refactor: 64 in-flight dicts x ~13 kB is
    the 0.85 MB the table shows, serialized events are ~21 kB so batch-bytes would make it worse, and
    smaller batches trade A linearly. Do not reopen without a batch design that beats
    64 x dict. D74 ran the arena app under `-X dev -W error::ResourceWarning` in sweep, memory and
    http modes: exit 0, no warnings, so the transport's socket and the source-context reader are
43. `tools/verify.sh` should now be green on every stage (conformance 0/440 files, mypy 0/258, ruff
    clean, pytest 900 passed). Read `/tmp/verify2.log` to confirm the whole chain rather than the parts;
    if a stage regressed, fix the stage before anything else, and if it is green, update STATE.md's gate
    line with the commit that proved it.
44. The arena narrative only survives a run because `_existing_state()` now feeds `main()` as well as
    `--render-only`. If a future edit to `report()` reorders sections, check a full run does not drop the
    "state of this table" block: it is hand-written prose that no run can regenerate.
45. `newrelic` is still skipped in the arena (collector redirect), so the field is eight targets measured
    and nine named. Emulating its redirect is the only way to a nine-target table; otherwise say "eight
    measured" whenever the table is quoted.
46. The biggest measured lever left on G is `re` compilation at import: 43 ms of the 131 ms `init`, 54
    eagerly-compiled constants in `redaction.py`, of which a representative capture touches 24 of 51
    (D88). Making the non-default families lazy is the change; re-run G and E together, because E is where
    it could cost, and a G win paid for with an E regression is not a win.
42. Highest-value hygiene item, unclaimed by any earlier session: `tools/verify.sh` is red from before
    this branch (D83 - 62 conformance problems, 17 mypy errors, pytest already green at 900/55). A green
    gate is worth more than another score row: start with the mypy errors in `transport.py` (two
    duplicate attribute definitions, one tuple/list assignment), then sweep comment tokens file by file
    from the conformance list, re-running `python3 tools/conformance.py` after each file so the count
    only ever falls. Do not "fix" it with a wider allowlist.
41. D82 added the django-asgi row (H2 now 15 paths / 14 frameworks, all clean). The django ASGI probe
    is a template for other dual-path frameworks: check `sanitize_statement`-style safe shapes before
    adding a row, because a row that reports `path` instead of a template is a regression to the claim.
    Next: an ASGI host with the middleware installed the way a deployment does it (`ASGI_APPLICATION`
    plus a real server), then the E inline-path probe.
47. ~~django-ninja~~ DONE (D125): `NinjaAPI.on_exception` is patched, so the `@api.exception_handler`
    case (0 events before) now reports one. H2 has the row. Next framework-shaped gaps worth a probe:
    flask blueprints reporting the full rule, and an ASGI host that installs middleware the way a
    deployment does (uvicorn + `ASGI_APPLICATION`).
40. D81 audited every self-emitted container (db statements sanitize to `?`, queue proxies carry
    attributes only, bodies are length-only, AI content passes through `_deliver`, breadcrumbs masked).
    G headroom measured: init is 88-100 ms and is ~85% imports, integration imports are 11 ms in total
    and delivery after capture is 6.6 ms, so G has ~10-15 ms of realistic slack (lazy regex compile in
    `core/redaction.py`, 54 patterns, ~10 ms). Rejected for now as churn against a best-in-field A/E.
    Next: breadth in H2 - a 15th framework (`django-ninja`, installed in the project venv, exercised
    through the django instrumentation).
39. D80 closed the URL-query gap on span attributes. The capture-path file now covers message,
    exception, logging, breadcrumb and span containers. Next in order: the same treatment for the
    other span-attribute shapes the instrumentation emits by itself (db.statement parameters, forms),
    more H2 frameworks, an E probe that exercises the inline path as well as the worker.
38. D79 found the first container leak (sibling bind parameters) and settled the 17:50 p99 as noise.
    Guard is `tests/test_redaction_capture_paths.py`, which asserts on the uploaded JSON rather than on
    bare strings - extend it, not just the string matrix, whenever a container shape is suspected. Next
    in order: the same capture-path treatment for spans/transactions and breadcrumbs (queue and console
    bodies), more H2 frameworks, an E probe that exercises the inline path as well as the worker.
    Harness note: the 16:37 H2 bottle row failed with `ChildProcessError: [Errno 10]` and passed on
    the 16:50 rerun; treat a single n/a row as a harness flake, not a regression, but rerun before
    claiming the table.
    (Original lead kept for context: 4.27 MB vs sentry 0.62.)
    Measured 2026-12-24, not a leak (six rounds of 200 captures plateau at 38.0 MB) and not
    tracemalloc overhead (4.35 MB with tracemalloc off). So ~14 kB of arena growth per event.
    Leads, in the order worth checking: (1) the source-context window — we keep five lines before
    and after each frame, sliced from a `splitlines()` copy of the whole file, which allocates a
    full list of strings per frame; caching the split lines per filename or reading only the window
    would cut it; (2) `locals` capture copies up to 50 entries per frame per event; (3) redaction
    builds new strings for every value it walks. Measure with `run.py --render-only` only for
    rendering; the D number needs a real run.
22a. **H: bugsnag, honeybadger and ddtrace emit nothing for a flask-handled 500** even with
    their own integration installed. Probed 2026-12-24 (collector record count, wire bytes and
    decoded event count per SDK):
      - bugsnag: 1 record, 356 bytes — and it is a `sessionCounts` payload, not an error. Its
        flask handler does not report a handled `ValueError` at all, so the 0 is bugsnag's own
        behaviour, not a decoder gap. Would need `PROPAGATE_EXCEPTIONS`/`app.debug` experiments to
        see whether any configuration makes it report; not obviously worth it.
      - honeybadger: 0 records. `FlaskHoneybadger(app, report_exceptions=True)` with
        `force_sync=True` still sends nothing.
      - ddtrace: 1 record, 0 wire bytes, and at exit it logs "Shutting down tracer with 11 spans.
        These spans will not be sent": the flask request span never finishes, so the trace is
        never exported. Setting `DD_TRACE_PARTIAL_FLUSH_ENABLED=true` +
        `DD_TRACE_PARTIAL_FLUSH_MIN_SPANS=1` makes it export 3 spans (and the decoder then needs
        ddtrace's `http.*` meta mapped into `request`, which `decode_ddtrace` does not do).
        **Reverted and left at defaults** so ddtrace's A/E/F numbers stay comparable to the run in
        SCORES.md; if a future session enables partial flush, all nine must be re-run and D66's
        table updated.
22. cherrypy's route is still the concrete path: `default(self, order_id)` dispatch has no
    template to report. If cherrypy grouping matters, that needs a dispatch-rule scrape.

## Parked / needs a decision
- newrelic: to score it fairly someone must emulate the New Relic connect handshake
  (`/agent_listener/invoke_raw_method?method=connect` with a valid `agent_run_id`) *and*
  the API redirect it performs first, or run a real NR account. Not the arena's job today.
- ddtrace/flask: `ddtrace.patch(flask=True)` yields no error payload for the H scenario in
  this harness. If H is to be a real comparison for ddtrace, its flask integration needs
  to be verified against a minimal app outside the arena first.

## How
- One gap per cycle: probe -> fix -> rerun `python3 -m benchmarks.arena.run <all sdks>` ->
  keep only if numbers improve and nothing else drops -> gate -> commit
  STATE.md/NEXT.md/DECISIONS.md.
- Careful: the arena rewrites `.agent/SCORES.md` from whatever targets it ran, so a
  strelton-only run wipes the competitor table *and* the hand-written state section. After a
  partial run, `git checkout .agent/SCORES.md` and merge only that SDK's rows; after a full run,
  re-add the state section (it is not generated). Both were done at 11:32 on 2026-12-24.

10. **Strelton init is ~92 ms of module loading** - RE-MEASURED (D101), first slice done (D102 see below), and the answer changed:
   it is not regexes. 157 modules are imported during init and `import strelton._facade` alone is
   78 ms; optional integration modules add 11 ms; redaction compiles are 19.6 ms of which 9.8 ms is
   the structural alternation that already runs on a daemon thread (`warm_structural_secret`), so
   only ~10 ms is on the critical path. Deferring compiles therefore buys ~10% and costs hot-path
   resolution in the module that decides whether a secret leaks - declined (D88's trade-off still
   holds, just smaller than believed). Next step is lazy `_facade` imports with a per-module budget
   and the arena G column (first event) as the guard, because lazy imports move cost to first
   capture. Section G: bugsnag 82 ms first event vs strelton 142 ms.
20. **deps footprint**: strelton 7 distributions / 2.1 MB against otel 29 / 9.4 MB and ddtrace
    29.5 MB own. Worth re-checking after any dependency change so the lead stays real.
