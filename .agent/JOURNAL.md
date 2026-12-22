
## 2026-12-22T10:15Z Scorecard regenerated in this sandbox: 49/49 across every axis
Ran `.agent/scorecard/score.py` here because the daily sandbox limit blocks new
automation sandboxes. Both process apps are present. Strelton captured 49/49,
correct type 49/49, source lines 49/49, no secret leak 49/49, overhead 0.3us,
peak 0.4kB. sentry-sdk: 46/49 captured, 42/49 type, 45/49 source, 38/46 secret
clean, 531.1us, 22.7kB. Zero failing cases. Next: work down BACKLOG.md, highest
user harm first.

## 2026-12-22 10:05Z Gate verified on 40112c06 from an existing conversation
The account hit its daily sandbox limit, so every automation tick was skipped
with kind=daily_sandbox_limit and no sandbox was created. Rather than keep
reconfiguring, the work continued in an existing conversation: synced to
40112c06 (17 commits from earlier runs), ran the full gate and got 568 passed,
56 skipped, EXIT=0. That closes step 1 of the merged next-step list. Next is
regenerating the scorecard with process_app and mp_app both present.
## 2026-12-22T09:08Z Pool task failures were labelled handled: true (fixed, drill added)

Two runs did BACKLOG 2b at the same time. The concurrent run's `_CapturedTask`
in `runtime/process.py` landed first, so this run dropped its own
worker-side `runtime/pool_capture.py` (kept at /tmp/my_pool_capture.py for the
transcript) instead of forcing a push.

What was still wrong in the landed code: `install_pool_capture` was wired to
the public `capture_exception`, so every pool task failure arrived as
`mechanism={"type": "manual", "handled": true}`. A task that raises and whose
result is never read is unhandled - this is the same wrong-data class as the
framework bug in the operator report. Probe before: `manual`/`True`; after:
`multiprocessing.pool`/`False`.

Fix: the facade passes a capture that sets
`mechanism={"type": "multiprocessing.pool", "handled": False}`. The landed
work had no drill, so `pool-capture` was added: real `fork` Pool, real ingest
server, asserts one event per failure, the child frames (`boom`, `helper`),
the unhandled label, `map` still raising, and a clean pool staying silent.
Regression test `test_pool_worker_error_is_labelled_unhandled` covers the
label in the suite.

Verified on the rebased tree: probe apply_async 1 event, map 1 event, clean 0;
tests/test_pool_capture.py 5 passed; drill `pool-capture` PASS 1010 ms; ruff
all checks passed; conformance 440 files 0 problems; mypy 259 files clean. The
full gate was green at 565 passed / 61 skipped on the parent commit; this
delta is small but the next run must re-run `bash tools/verify.sh` to record a
gate on this exact tree.

Duplicate work cost this run about 15 minutes: the advisory lock did not stop
a third push from landing mid-run (push rejected at 08:53Z and again at
09:07Z). BACKLOG 0 stays the top item.

## 2026-12-22T08:5xZ TASK-011 forked child crashes were lost (fixed)

User problem: every crash inside a forked worker - gunicorn/celery prefork,
`multiprocessing.Process` - produced no event at all. Evidence before the fix:
a `mp.Process(target=boom)` child died with exit code 1 and `EVENTS: NONE`
(/tmp/probe/p4.py); the same probe after the fix reports one event with the
real `boom` frame.

Root cause (not a guess - read from CPython 3.13 source): `multiprocessing.
BaseProcess._bootstrap` catches the child exception with a bare `except:` and
only calls `traceback.print_exc()`. `sys.excepthook` never runs in the child,
so strelton's installed hook cannot see it. sentry-sdk has the same blind spot.

Fix: `strelton.runtime.process_capture.install_process_capture(handler, flush)`
wraps `BaseProcess.run` once, captures the exception with `core.stack.
capture_exception`, labels it `mechanism={"type":"multiprocessing",
"handled":False}` and `child_process={name,pid,target}`, flushes, then
re-raises so multiprocessing still prints the traceback and exits 1. Wired into
`_facade._init_impl` with `flush=lambda: flush(2.0)`. The `child_process` key
(not `process`) is deliberate: `process` is a reserved event field that the
finalizer overwrites, which silently dropped the first version's detail.

Tests: tests/test_process_capture.py, 5 tests. Two of them (captured, labelled)
fail with the wiring removed - verified by deleting the facade call and
re-running, 2 failed / 3 passed - and pass with it. Also covers idempotence,
reversibility, a clean child emitting nothing, and a raising handler never
changing the child's exit code.

Scorecard: new `process_app` with 3 planted failures (child process crash,
unraisable `__del__`, capture after `os.fork`). runner.py gained
`cross_process` + `sink_path` so a child's events are written to JSONL and
merged back, and score.py gained an `expect_mechanism` check. Measured:
strelton 3/3 captured, sentry-sdk 2/3 - sentry loses the child crash.
Unraisable and after-fork already worked in strelton; the scorecard now proves
it instead of assuming it.

## 2026-12-22T08:19Z TASK-010 editable install + pytest11 collision (fixed)

Reproduced both halves in throwaway uv venvs, fixed the causes, gate green at
553 passed / 61 skipped.

- `uv pip install -e packages/strelton` left a 259-file copy in site-packages
  next to `_strelton.pth`; `import strelton` resolved to the copy, so every edit
  under packages/strelton was silently ignored. Root cause from hatchling 1.33
  `builders/wheel.py`: `build_editable_explicit` appends `recurse_forced_files`
  after the pth, and a force-include-only config maps no packages in detection
  mode and ships the real files.
- Replaced the force-include table with an include of `**/*.py` and
  `py.typed`, a sources map of the empty prefix to `strelton`, and
  `dev-mode-dirs` of `..`. Site-packages now holds only `_strelton.pth`,
  `import strelton` and its submodules resolve to the source tree, and
  `import logger` stays impossible (no namespace pollution).
- `uv build --wheel` after the change: 258 modules plus py.typed, 0 missing,
  entry points intact.
- pytest11 entry point renamed `strelton` to `strelton.qa_plugin`, so a conftest
  declaring `pytest_plugins = ["strelton.qa_plugin"]` hits pytest's early return
  instead of `ValueError: Plugin already registered under a different name`.
  Verified both directions with the real plugin manager and a real pytest run.
- tests/test_packaging_wheel_contents.py: 4 to 7 tests. ADR 0077 corrected.

Not run this heartbeat: the scorecard. The change touches packaging metadata
only, no runtime module, so no scorecard number can move; the next run must
rerun it before quoting any timing figure.

## 2026-12-22 08:40Z Guarding the timing budgets with a test
Problem: the harness now evaluates max_capture_ms and max_deliver_ms, but no
test in tests/ asserts that. A one-line edit to score.py could drop either
check and the scorecard would still print green - exactly the failure mode
that created TASK-007.
Fix: tests/test_scorecard_timing.py (5 tests, real code, no mocks). It fails
when a spec declares a budget that score.py does not evaluate, when
bounded_time / bounded_delivery leave CHECK_KEYS, when a 4x-budget capture or
delivery passes, when the measurement is missing, or when a real 5 MB capture
plus flush takes 2 s or more.
Measured on this host: strelton capture is enqueue-only (~0-1 ms) while
sentry-sdk serialises inside capture (19.8 ms for the 400-frame case) and
takes 4.7-6.9 ms to flush on close.
Note: an earlier commit of mine on this task re-implemented the budget in
runner.py/score.py; that work was already done upstream in a stronger form
(median of 5 capture samples plus a separate delivery budget), so I dropped
the duplicate and kept only the test.
Gate: 544 passed, 61 skipped, EXIT=0.

## 2026-12-22 08:30Z TASK-005 finished by two runs; this run wired the release gate
A concurrent run landed the installed-wheel proof at 07:47Z while this run was
building the same evidence independently. Its artifact set is better: a
standalone tools/wheel_audit.py, tests/test_packaging_wheel_contents.py, and
STRELTON_SCORECARD_INSTALLED=1 so the scorecard itself runs against an
installed distribution (9 cases across all 6 apps). This run's first commit
duplicated that, so it was dropped by resetting onto the newer base rather
than merged; my own test file was deleted in favour of theirs.
What this run added, because it was genuinely still missing: the release gate
never checked wheel completeness. tools/release_gate.py:wheel_info audited
py.typed, .pth, metadata placement and version, but a wheel that silently
dropped modules passed. It now delegates to wheel_audit.source_names() and
appends "wheel drops N runtime modules: [...]" to problems. Two tests in
tests/test_release_gate.py build synthetic wheels (complete, and one missing
strelton/_json.py) and assert both directions; both pass, 13 tests green
across test_release_gate.py and test_packaging_wheel_contents.py.
Independent evidence from this run before the reset, kept because it was
measured separately: the 1.6.7 wheel carries all 259 .py/.typed members with
0 missing and 0 extra; the installed copy imports in 11.8 ms median; console
scripts strelton/doctor/manifest work; four Flask scorecard cases give
identical event count, type, frame count and context_line between wheel and
PYTHONPATH=packages. Note the wheel yields 2 events per Flask failure: one
exception event and one request event, not a duplicate.
Lesson for the loop: two runs on a 5 minute schedule will collide on the same
top backlog item. Check FETCH_HEAD before starting, and prefer the
unclaimed second item when the top one is already in flight.
Shutdown verification, commit 81a552c: gate green at 541 passed, 61 skipped
(GATE_EXIT=0; conformance 436 files 0 problems, ruff clean, mypy 258 files
clean). Scorecard rerun at 08:45Z shows no regression: strelton 43/43
captured, 43/43 type, 43/43 source, 43/43 secret, 0.3us overhead, 0.4kB peak;
sentry-sdk 42/43, 38/43, 41/43, 34/42, 521.7us, 19.3kB.

## 2026-12-22 08:10Z TASK-005: the package is proven from an installed wheel
Problem: every probe in this repo ran with PYTHONPATH=packages, so nothing
had ever proven that the artifact users install actually works. A missing
module, a broken entry point or a dropped py.typed would ship silently.

Evidence gathered (all real, no mocks):
1. `uv build --wheel --out-dir /tmp/wheelout packages/strelton` ->
   strelton-1.6.7-py3-none-any.whl, 264 files. A script compared every .py and
   .typed under packages/strelton with the archive: 0 missing, 0 extra. The
   hatch force-include mapping is currently complete.
2. Installed the wheel into a fresh venv (/tmp/clean, python 3.13.15).
   `strelton.__version__` 1.6.7, module paths resolve inside site-packages.
   `strelton` and `strelton-run` console scripts and `python -m strelton` all
   print usage and exit 0. Entry points present: console_scripts strelton,
   console_scripts strelton-run, pytest11 strelton=strelton.qa_plugin.
   strelton/py.typed present.
3. Functional probe from a real file: init(dsn, dry_run=True, handler=...)
   returns True, capture_exception returns an event id, flush delivers 1
   event whose frame carries context_line 'raise ValueError("wheel probe
   boom")' plus pre/post context. BUG-3 holds in the installed copy too.
   (A heredoc probe showed context_line missing only because the code came
   from stdin, not from a file; not a packaging bug.)
4. Installed flask, fastapi, django, celery, httpx, requests into /tmp/clean
   and ran 9 scorecard cases through runner.py with NO PYTHONPATH: plain x2,
   flask x2, fastapi, django, celery, stress x2. All 9 deliver events and pass
   every scorecard check (0 failing). stress_deep capture_ms 8.8 ms.
   Note: strelton.init() without a DSN returns False and captures nothing
   (same as sentry-sdk), so a DSN or connection is required even for dry_run.

Changes kept:
- .agent/scorecard/score.py: new `child_env()`; `STRELTON_SCORECARD_INSTALLED=1`
  drops PYTHONPATH so the whole suite can be pointed at an installed copy
  instead of the source tree.
- tools/wheel_audit.py: `source_names()` + a check that fails when a source
  file is absent from the wheel. Verified against a wheel I deliberately
  built without core/redaction.py: it reports
  "1 source files absent from wheel: ['strelton/core/redaction.py']".
- tests/test_packaging_wheel_contents.py: every package entry must appear in
  the hatch force-include table (catches "added a module, forgot the mapping"
  at gate time), plus both audit directions on synthetic wheels.
- tests/test_scorecard_timing_check.py: three tests for child_env.

Gate: green, 539 passed, 61 skipped, EXIT=0 (~4m15s).
Scorecard: NOT regenerated this run (no runtime behaviour changed, only
tooling). The recorded numbers in SCORES.md still stand from 07:27Z.

## 2026-12-22 07:27Z TASK-007: scorecard now evaluates max_capture_ms (bounded_time)
Problem: the stress specs carried `max_capture_ms: 50` but the scorer never
checked it, so "bounded" meant size only, never time. A 400-frame stack or a
5 MB message could block the host app indefinitely and the scorecard would
still say 43/43.

Fix, in three parts:
1. runner.py: added `_capture(sdk, exc)` and, for specs with max_capture_ms,
   times the SDK capture call directly (strelton.capture_exception /
   sentry_sdk.capture_exception), recording `capture_ms`.
   Critical detail: I first timed `sys.excepthook`, which reported 176 ms for
   the 5 MB message. That was traceback PRINTING to stderr, not capture:
   measuring capture_exception directly gives 1 ms. So the check must time the
   capture API, not the excepthook.
2. score.py: `bounded_time = capture_ms is not None and capture_ms <=
   max_capture_ms`; wired into the per-row flags, the broken-case detection
   (row.get, since most cases have no bounded_time), and a new SCORES.md row.
3. tests/test_scorecard_timing_check.py: three unit tests of checks()
   (slow -> False, fast -> True, unmeasured -> False). These fail before the
   score.py change because the key is absent.

Measured (real code, both SDKs):
- strelton stress_deep 12-14 ms, stress_huge_message 1-3 ms -> 2/2 bounded.
- sentry-sdk stress_deep ~91 ms, stress_huge_message ~51 ms -> 1/2 bounded.
sentry-sdk blocks the host app for ~90 ms on a 400-frame stack; strelton does
not. That is a genuine user-harm advantage, and now the scorecard proves it.

Full scorecard after: strelton 43/43 on every check (0 failing cases),
sentry-sdk 42/43 captured, 38/43 type, 41/43 source, 34/42 secret, 1/2 bounded.

Gate: green, 529 passed, 60 skipped, EXIT=0.

Note on the gate: my first attempt ran against a hand-built `.venv` where
sentry-sdk had pulled opentelemetry-api 1.46.2 and `uv run` overlaid a
different opentelemetry, so 4 fastapi tests died with
`ImportError: OTEL_PYTHON_LOGGER_PROVIDER`. Not a code bug: a clean env passes.
Documented the safe recipe in STATE.md.


## 2026-12-22 07:42Z Remote lock ref with heartbeat, tested against storage
The operator found the flaw in the first lock design: a lock file on local disk
is invisible to the next sandbox, so with a 5 minute schedule run B would clone
a branch A had not pushed and duplicate the work. Replaced with
refs/heads/runlock in the storage repository, held by an empty commit carrying
a run id and a timestamp, updated through --force-with-lease so the compare and
swap is atomic. Verified against the real repository: acquire succeeded, a
second acquire reported busy (exit 3), refresh moved the ref, release deleted
it, and a 41 minute old lock was taken over automatically. Live runs refresh
every 4 minutes and are stale after 12, which fits inside the 30 minute cap.
Pushes are never forced, so a stale run cannot clobber newer work.

## 2026-12-22 07:30Z Durable progress: public mirror, push on every commit
The supplied token belongs to amanjk293 with pull-only access to strelton/py,
so it cannot push there. Created amanjk293/strelton-py-progress (public) and
pushed master to main and automation/loop at 99f0363f. tools/push_progress.sh
pushes HEAD to both branches using GITHUB_TOKEN from the environment. Public on
purpose: reads work anonymously, so a run without the secret still clones and
works; only the push needs the token. Remaining manual step: add GITHUB_TOKEN
as a secret for the automation.

## 2026-12-22 07:20Z Persistence without credentials; wake interval to 5 minutes
The first automation run ended normally: the agent called finish, the Stop hook
checked its marker and the run closed, leaving nothing behind because the
sandbox is per-run and there is no push credential. Two changes:
- The durable store is now a bare repository at
  /workspace/.automation/state/py.git with branch automation/loop, outside the
  per-run directory, needing no credential. Runs fetch it at startup and push
  to it at shutdown, and must report whether it was found.
- The cron interval drops to 5 minutes so a stopped run resumes within 5
  minutes. Ticks that find a live lock exit without doing work.

## 2026-12-22 07:40Z Timeout cap is 1800s; lock window tightened to 35 minutes
The automation form rejects timeoutSeconds above 1800, so a run can never
last longer than 30 minutes. R-0 and D-002 now use a 35 minute lock window
instead of 100: any lock older than that belongs to a dead run and is taken
over, so a crashed run delays the loop by at most one tick.

## 2026-12-22 07:10Z asyncio loops were never hooked; duplicate thread events (7cd0ead2)
Extended the scorecard with 8 stress cases: exception chain, ExceptionGroup,
thread failure, asyncio callback failure, 400-deep recursion, 5 MB message,
breadcrumbs, locals with an allowlist. Two of them found real data loss.

1. asyncio. Hooks.install() looked for a RUNNING loop at init time and
   hooked only that. init() is called at import time, so there is never a
   running loop, so no loop was ever hooked. Every asyncio.run() after init
   produced a loop whose exceptions went nowhere: 0 events for a callback
   that raises. Fixed by wrapping asyncio.events.new_event_loop and
   asyncio.new_event_loop (asyncio.runners calls events.new_event_loop, so
   asyncio.run is covered) and hooking each loop, remembering the previous
   handler per loop id. Verified: mechanism asyncio, handled false, full
   stack ending in the user callback.

2. threading. A thread exception re-raised in the main thread produced TWO
   events (threading hook + excepthook). _emit() checked a
   __strelton_captured__ attribute that only the public capture path set.
   _emit now sets it after a successful capture.

Note for the reviewer: sentry-sdk 3.1.0 captured NOTHING for the same
asyncio callback case, so this is now a genuine advantage, not parity.

Stress results: chains 3 values, groups keep 3 children, breadcrumbs keep
order, locals keep only allowlisted names and the planted token never
appears, 400 frames truncate to 50, a 5 MB message produces a 6.5 kB event.

Gate green: 529 passed, 55 skipped; ruff and mypy clean.

## 2026-12-22 06:20Z Scorecard built; Django capture and type names fixed (29f7ec2e)
Built .agent/scorecard: 35 planted failures across plain/Flask/FastAPI/
Django/Celery, run through Strelton and sentry-sdk, scored on captured,
type, stack, source lines, request context, grouping stability, secret
leakage, capture latency and peak memory. Numbers in .agent/SCORES.md.

The first honest run found two defects that no existing test covered:
- Django captured NOTHING outside get_wsgi_application(): 0/5 cases. Fixed
  by calling install_django() at init. Now 5/5.
- Exception type was the raw qualname (app.fn.<locals>.Cls) in two places
  (core/stack.py and core/safe_value.py). Now module.ClassName.

Also fixed the scorer to count error events only: Strelton emits a separate
request-info event per web request, which is not a duplicate capture.

Standing comparison after fixes: Strelton 35/35 on every check; sentry-sdk
33/35 type, 18/23 context, 28/35 secret (it forwards planted GitHub tokens
and card numbers verbatim). Strelton's capture call is 0.3us vs 523us but
that is enqueue-vs-serialise, not a fair end-to-end comparison.

Gate green: 529 passed, 55 skipped.

## 2026-12-22 06:30Z BUG-1 and BUG-3 fixed (commit 398035c8)
Reproduced with real code, then fixed:
- BUG-1 REPRODUCED. `Redactor().redact("full_dispatch_request")` returned
  `[Filtered]`: any 20+ character run of `[A-Za-z0-9+/_=-]` was treated as a
  high-entropy secret. Fixed by recognising word-like snake_case identifiers
  (`_looks_like_identifier`) and by exempting code-identifier keys
  (function/module/filename/abs_path/package/symbol/transaction/logger/
  culprit) from value scanning. Verified provider token shapes (GitHub, AWS,
  Slack, Stripe, Google, JWT, cards, SSN, email, Bearer) are still redacted.
- BUG-3 REPRODUCED. Frames had only abs_path/filename/function/in_app/lineno/
  module. `_CAPTURE_SOURCE` defaulted to False. Now default True; frames carry
  context_line, pre_context, post_context, redacted, cached per file revision
  (lru_cache on filename+mtime+size+lineno), opt out with
  allow_source_context=False.
- BUG-2 NOT reproduced as `handled: true`. Worse: `mechanism` is `{}` for
  every exception, so unhandled errors are not marked at all. Next task.
- BUG-4 REPRODUCED: client_ip, headers and query appear both at event top
  level and inside `request`.
- Found the gate was red at HEAD (mypy method-assign in frameworks_auto.py);
  fixed. Also found `uv pip install -e` yields a stale non-editable copy.
- Full suite: 525 passed, 55 skipped, 1 flaky failure
  (test_trace_cross_service, passes in isolation).
# JOURNAL (newest first)

## 2026-12-22 05:45Z Baseline
- Imported upstream master `80b49d95` (v1.6.7) into `/workspace/project`.
- Created the `.agent/` memory system: STATE, BACKLOG, DECISIONS, JOURNAL,
  BLOCKED, SCORES, VERDICT, REVIEW_PROMPT.
- Created the perpetual automation (hourly) so the mission restarts after any
  interruption, including a credit-limit reset.
- Next: verify the four known bugs with executable evidence.

No claims yet. Nothing has been measured in this workspace so far.

## 2026-12-22 08:30Z Delivery budget, median capture sampling (on top of ac49f61)
A concurrent run landed the capture-time check at ac49f61 while this run was
working; this run rebased onto it and kept only what ac49f61 lacked.
Added:
- runner.py samples five fresh captures and reports the median, so one slow
  sample cannot flake the check.
- max_deliver_ms: the flush is timed too, and score.py fails
  bounded_delivery when it is unmeasured or over budget. Delivery is where a
  transport or finalizer regression would show up silently, and it is where
  sentry-sdk costs most: stress_deep 31.3 ms delivery vs strelton 0.27 ms.
- bounded (event size) is now a reported check, so a size regression fails a
  case instead of being computed and dropped.
Measured on this host: strelton stress_deep capture 9.15 ms, deliver 0.27 ms;
sentry-sdk 39.94 ms and 31.26 ms.
tests/test_scorecard_timing_check.py extended to 8 cases covering slow, fast
and unmeasured delivery plus the spec wiring.

## 2026-12-22 09:05Z Duplicate-work collision and the otel pin recipe
This run cloned 94806eeb and worked TASK-007 (make the scorecard evaluate
`max_capture_ms`) without knowing a parallel run had already done the same
task on ac49f61/729dbe45 and pushed it. The push was rejected as
non-fast-forward, the 4 upstream commits were read, and this run's three local
commits were dropped (patch kept at /tmp/mywork in the transcript). Nothing was
rewritten on the remote; the local commits had never left the sandbox.
Cause: STEP 0 guarded on `/workspace/.automation/state/RUN.lock`, a local file
the next sandbox cannot see. ce80d418 added `tools/lock.py`, which holds
`refs/heads/runlock` in the storage repository. Future runs must acquire that
remote lock before working; a local file is not a lock.
Unique evidence this run adds: a pre-built `.venv` works for the gate when all
three opentelemetry distributions are pinned to the version the `uv run` overlay
resolves (1.45.3 / 1.45.3 / 0.66b3). Full gate green from that venv: 534 passed,
56 skipped. The 4 ImportError failures reproduce at the previous commit with
the identical command, so they are an environment fault, not a code regression.

## 2026-12-22 07:58Z TASK-006 would not reproduce; celery task state fixed instead
STEP 2 said the exact next step was the flaky cross-process trace test. It did
not reproduce, and I spent the first 12 minutes proving that rather than
assuming either way:
- tests/test_trace_cross_service.py alone: 3 passed, 15 consecutive repeats
  green.
- After tests/test_phase1_integrations.py (the suspected import-hook
  polluter): 16 passed.
- Full suite with the verify.sh extras (pytest, requests, httpx, flask,
  bottle, fastapi): 541 passed, 61 skipped in 255 s, exit 0.
So the earlier /tmp/suite.log failure is not reproducible in this sandbox. It
is recorded as BLOCKED B-002 with the exact commands, so a future run can
retry it under load instead of re-deriving the same evidence. The backlog row
stays, marked NOT REPRODUCED, not deleted.

Worked instead: BACKLOG #4, a wrong-data bug. A failing Celery task emitted
`{"status": "error", "state": "ok"}` because `CeleryInstrumentation.after`
defaulted `state_name` to "ok" and only the span/status used the error. Any
dashboard or alert grouping by `state` counted a crashed task as healthy. The
success path also used a lowercase "success", which is not a Celery state.
Fix: `after` derives FAILURE when an error is present, and both wrappers pass
SUCCESS explicitly, so a task event's `state` is always Celery's vocabulary.
- Failing test first: tests/test_celery_task_state.py, 3 failed before the fix
  (status="error" with state="ok").
- After: 3 passed. No celery install needed - it drives the real
  `instrument_celery_task` and `CeleryInstrumentation` with a task-shaped
  object.
- Against the real library: `uv run --with celery python3 -m drillkit celery`
  PASS 545.7 ms, with the drill tightened to assert state=="SUCCESS" on the
  success event and state=="FAILURE" on the failure event.

Scorecard after the fix (2026-12-22T08:03Z, 43 planted failures, 6 apps):
strelton 0 failing cases; captured 43/43, type 43/43, stack 43/43,
source 43/43, context 23/23, no_secret 43/43, bounded_time 2/2,
bounded_delivery 2/2, capture call 0.3 us, peak 0.4 kB.
sentry-sdk 18 failing cases (captured 42/43, type 38/43, no_secret 34/42).
The celery app's events now report state=FAILURE where status=error.
Gate after the change: 544 passed, 61 skipped, ruff and mypy clean.

Push collision again, with the remote lock held. This run acquired
`refs/heads/runlock` at 07:51Z (refresh at 08:00Z) and still had its push
rejected: a second run had pushed 3dfcb92 and 2e7a52a on the same base
81a552c. The lock is advisory only; nothing in the push path reads it. So
BACKLOG #0 is downgraded from done to partial, with the concrete fix named:
`tools/push_progress.sh` should refuse to push when the remote lock's owner is
not this run id, and `tools/lock.py` should be called by the push, not only by
STEP 0. Rebase, not rewrite: the two local commits were replayed onto 2e7a52a
and only .agent/STATE.md needed a hand resolution.

## 2026-12-22T08:50Z - pool worker errors were silent for both SDKs
Resumed TASK-011 (BACKLOG #2). Built `.agent/scorecard/apps/mp_app.py` with
the three loss modes a real service has and the scorecard never planted:
a `multiprocessing.Pool` worker that raises, an unraisable `__del__`
exception, and a capture in a forked child. Measured before touching the
SDK: `mp_pool_worker` returned `events: []` for BOTH strelton and sentry-sdk;
`mp_unraisable` and `mp_after_fork` already produced one event each.
Cause: `multiprocessing.pool.worker` catches the task exception and sends it
over the pool pipe to an AsyncResult. Nothing raises it again, so no hook
fires - a crashed pool worker was invisible.
Fix: `install_pool_capture` in `strelton.runtime.process`, called by `init`
with `capture_exception` and `flush(2.0)`. It patches `Pool.__init__` to
proxy `_taskqueue`, and wraps each task function in `_CapturedTask`, a
module-level picklable callable that captures, flushes and re-raises.
Details that mattered: (1) a closure wrapper is not picklable, so the
wrapper had to be a class with `__reduce__`; (2) Python 3.13 queues
`([tasks], marker)` with a list or generator, not a bare 5-tuple, and `map`
sends `mapstar` with a generator of `(func, args)` pairs - all three shapes
are handled; (3) `_helper_reraises_exception` must not be wrapped or the
pool wraps the exception twice.
After: strelton captures all three (3/3), sentry-sdk 2/3. Tests:
tests/test_pool_capture.py, 4 tests, red before and green after, including
"pool semantics unchanged" (map results, error_callback, map re-raise).
Gate: ruff and mypy clean, 556 passed, 61 skipped, 1 failed -
`tests/test_ultimate.py::test_sigint_flushes_queued_event`, which passes
alone (1.2 s) and failed in two consecutive full runs. It sleeps a fixed
0.3 s then signals a child that is still starting up under load, so the
signal can land mid-init. Recorded as BLOCKED B-003 with the fix direction
(readiness marker instead of a fixed sleep) rather than weakening it.
