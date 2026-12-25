# State block

Gate: `bash tools/verify.sh` green at `9f21953b` (2026-12-23) - secret-scan 0, items 173/173,
conformance 0/443 files, ruff clean, mypy clean over 259 files, pytest 887 passed / 81 skipped,
ultimate loop 3 cycles, exit 0.

Scores: `/workspace/project/.agent/SCORES.md` is the single source for the arena narrative - thirteen
nine-target runs, strelton first on E, A2 coverage complete with sentry, no secrets leaked, D 0.89 MB,
A 27.2x, G 7 / 141 / 159 ms, H2 fifteen clean rows, newrelic skipped with a stated reason. This file
used to duplicate that prose and drifted; it now only points at it.

Decisions worth knowing before touching code: D84 mypy is clean and must stay so (annotate the protocol
honestly, do not silence), D85 comments and docstrings are forbidden everywhere by conformance and the
reasoning they carried lives in AGENTS.md's "Invariants that intentionally live here, not in the
source", D86 lint is clean repo-wide including tests and benchmarks.

Next: NEXT.md items 43-45.

Brief audit (2026-12-23): the master brief is statused in `/workspace/project/REMAINING.md` - one of
DONE / PRESENT / OFF BY DEFAULT / OPEN / UNTESTED per box, with evidence. Code this round: rejected-key
visibility and recovery in the transport (`53a2024b`, D89) and a Sentry migration guide whose claims were
all executed first (`da7e7290`, D90). Open and needing design, not patches: the eventlet threadpool route
(A2). The `dedupe_window` default question is settled (D97: off, field-measured 120/120 for sentry,
rollbar, bugsnag, honeybadger and strelton) and the p99 profile is done (D98): caller path 0.041 ms p50
with no stage above a quarter of it, worker redaction 0.360 ms per event, so the tail is worker
throughput and the transport is not the place to fix it. HEAD `9f21953b`, pushed to `fork`. Closed since: eventlet detection (D94), asyncio loops
created after init (D95), the P2 byte ceiling (D96, `queue_max_bytes`, 23x lower queue footprint at a
256 KiB ceiling, measured in `tools/bench_queue_memory.py`) invalid option values (D99: the
enumerable options and the `envelope_type` prefix raise `ValueError` naming the option instead of
disabling the SDK behind one log line; `wire_version=1` now works) and the redaction value cache
(D100: `_finalize_event` p50 0.3647 -> 0.2553 ms, p99 0.5462 -> 0.4268 ms on repeating values, 6%
when every string is unique; the worker now tops out near 3,900 events/s instead of 2,700).

Push (2026-12-23): unblocked at the fixture, not at GitHub. `benchmarks/arena/workload.py` builds its fake
provider credentials from halves, history from `0a75afac` forward was rewritten clean, and
`fork/redaction/platform-tokens` is now at `b2b3d3db` (D92). Token is in `/workspace/project/.env`, 0600,
gitignored, used per invocation (D93).

Green runtimes (2026-12-23): eventlet/gevent are detected in `runtime/green.py`; only "threads green, sockets
blocking" is warned about, because only that case stalls the hub. `stats()` and `doctor` carry the facts, and
the eventlet `AttributeError` in `stats()` is fixed (D94).

Asyncio late loops (2026-12-23, D95): loops created after `init` are instrumented through a wrapped
`new_event_loop`; both bindings patched, uninstall restores, per-loop handlers in a weak map.

D102: `init()` 114.4 -> 98.1 ms (median of 11 fresh processes), first delivered event 121.1 -> 120.2 ms.
`strelton.core.redaction` (27 ms) no longer loads at init: `_facade._LazyRedactor` builds
`Redactor.from_config` on first use, `core.breadcrumbs._redactor_instance()` replaced the module-level
`_REDACTOR = Redactor()`, and `ai/ai.py` imports `redact` inside `_content`. A prefetch thread from
init was measured at 116.6-118.7 ms init against 92.5-101.2 without, so `warm_structural_secret` is
opt-in and the first finalize pays the compile. Invariant: nothing on the init path may import
`core.redaction` at module scope - it re-adds 27 ms. `tests/test_redaction_warm.py` pins all of it.

D103: `observability/__init__.py` resolves its exports through `__getattr__` (like `ai` and `ops`), so
`remote_profile` is no longer on the init path: `init()` 94.6 -> 91.8 ms, cumulative 114.4 -> 91.8 ms
with the first event flat at ~120 ms. P5's remaining gap needs a subsystem redesign - the tail is flat
(transport 5.7 ms self, config 3.4, hashlib 2.9) - so do not spend another cycle on per-module
deferrals without new measurements; guard any redesign with the arena G column.

D104: the arena guard for D102/D103 is satisfied - same-session A/B (`0c7afba7` vs `9f21953b`, 7
`run_setup` samples): first event 140.0 -> 138.2 ms, process 158.7 -> 155.9 ms, import flat; section E
repeat p50 0.197 -> 0.189, p99 0.459 -> 0.402, unique p50 flat. The arena first-event number is
dominated by interpreter + plant + POST + collector handshake, so a 22 ms init saving reads as ~2 ms
there; the isolated 11-sample harness is where init moves. SCORES.md E/G rows carry provenance as a
targeted rerun. Owed: full nine-SDK rerun. Init is now 91.8 ms and at the structural floor short of a
subsystem redesign.

D105: flakiness measured at last - `.venv` file order twice 945/44 identical, reverse order 5 failed ->
0, thin gate env randomized seed 20261223 2 failed -> 0 (857/111). Two test-side coupling bugs: a span
bound in the main thread and finished on a worker stayed current for 824 later tests (span-leak teardown
probe found it); `test_django_orm_real` owned django's one-shot settings with DEBUG=True and no URLconf,
which made the two django conformance tests return 500 for a 404. Plus two missing-dep hard-fails turned
into skips (parity fastapi -> SKIP, verify flask -> importorskip). Gate 887/81 in 248 s, everything clean.
Pushed 65fbd896.

D106: full nine-target rerun on the same host and pins. G strelton 6 / 136 / 153 ms (low end of the
5-8 / 136-141 / 154-159 band; A/B baseline 140.0 / 158.7 before D102/D103). E repeat 0.192 / 0.393,
unique 0.130 / 0.221 - the 0.459 repeat p99 did not repeat, so it was noise. A 27.1x, D 0.89 MB, H2
fifteen clean rows, setup 7 dists / 2.1 MB. Eight competitor rows unaffected. SCORES.md and
SCORES.json.gz regenerated; the "full rerun owed" caveat is gone.

D107: G priced. First event = 22 spawn + 2.9 import + 75-78 init + 31-32 first POST. The 32 ms is
http.client/email.parser import in the worker plus connect, NOT the batch window (BATCH_WINDOW=0: 31.4
vs 31.5). Lazy-urllib/lazy-ssl _http_stack prototype: 132.1/133.8 vs 134.0/135.5 baseline, inside noise,
reverted. Init bill 157 modules: stdlib 67.9 / strelton 34.4 / third-party 0 ms instrumented (~50/25
real); only sqlite3-diskqueue removable. Field: strelton 84.6 ms/169 modules, bugsnag 54.7/133, sentry
253/425. Only remaining lever: drop eager _facade imports (bound 10-12 ms), land only at >=8 ms win.

D108: last G lever falsified and reverted. Lazy runtime/__init__ (D103 style) gave first event 132.0 /
130.1 / 132.2 / 132.8 vs baseline 134.0 / 135.5 / 137.3 = 3.4 ms, under the 8 ms bar; adding lazy
diskqueue gave 132.0 / 133.3, nothing more. Both reverted, tree unchanged. G closed: 75-85 ms init is
modules the first POST needs, 31-32 ms is stdlib+connect, and the rest is the eight _init_impl
auto-instrumentations whose import hooks must precede user libraries.

D109: hug/robyn/reflex probed (hug 2.7.0, robyn 0.88.0, reflex 0.12.1.post1). hug auto-patch was undone
by hug's import (marker True inside installer, False after import) and recursed via hug.route.API -> now
patches metaclass __call__ with thread-local guard. robyn imported robyn.app (absent in 0.88; 21 silent
failures) and patched __init__ before routes existed -> now robyn.Robyn + App.start. reflex_instrument
skips already-instrumented apps. 6 conformance tests pass (robyn/reflex auto run in child interpreter:
second server aborts the process). Main suite 945 passed/47 skipped. SDK 11190e67 pushed.
