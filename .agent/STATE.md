Updated: 2026-12-22T09:00Z
Phase: A (perfect error events) -> B (frameworks) transition
Last good commit: 40112c06 (full gate green: 568 passed, 56 skipped, EXIT=0, verified 2026-12-22T10:05Z in an existing conversation, not a new sandbox)

## Done
- TASK-011 DONE (this run): forked child process crashes produced NO event.
  CPython's `multiprocessing.BaseProcess._bootstrap` catches the child
  exception with a bare `except:` and only calls `traceback.print_exc()`, so
  `sys.excepthook` never runs in a forked child and no hook-based SDK can see
  the failure. Probe `/tmp/probe/p4.py` at 08:31Z: `mp.Process(target=boom)`
  child exited 1 with `EVENTS: NONE`; sentry-sdk also loses it.
  New `strelton.runtime.process_capture.install_process_capture(handler, flush)`
  wraps `BaseProcess.run` once, captures with `core.stack.capture_exception`,
  labels `mechanism={"type":"multiprocessing","handled":False}` and
  `child_process={name,pid,target}`, flushes, then re-raises so
  multiprocessing still prints the traceback and exits 1. Wired in
  `_facade._init_impl`. ADR 0078. Tests: tests/test_process_capture.py (5);
  the 2 capture tests fail with the wiring removed (verified: 2 failed,
  3 passed) and pass with it.
  Scorecard: new `process_app` (child crash, unraisable `__del__`, capture
  after `os.fork`), runner `cross_process`/`sink_path` for cross-process
  events, `expect_mechanism` check. Measured: strelton 3/3 captured,
  sentry-sdk 2/3. Unraisable and after-fork already worked; they are now
  proven rather than assumed.
  Detail worth remembering: `process` is a RESERVED event field that the
  finalizer overwrites - use `child_process` for child details.

## Earlier
- TASK-010 DONE (this run): `uv pip install -e packages/strelton` installed a
  stale non-editable snapshot AND the pytest11 entry point collided with
  tests/conftest.py (`ValueError: Plugin already registered under a different
  name`), breaking the repo's own gate. Two root causes, both proven:
  1. hatchling applies `force-include` to editable builds too
     (`build_editable_explicit` appends `recurse_forced_files`), and a
     force-include-only config maps no packages in detection mode, so the
     editable wheel shipped all 259 real files. site-packages precedes the
     `.pth`, so the snapshot shadowed the source tree and edits were silently
     ignored. Replaced force-include with `include` of `**/*.py` plus
     `py.typed`, a `sources` map of the empty prefix to `strelton`, and
     `dev-mode-dirs` set to `..` (the parent of the package directory).
     Evidence: /tmp/t15, /tmp/t16 - `import strelton` resolves to
     /workspace/work/packages/strelton/__init__.py, site-packages holds only
     `_strelton.pth`, and `uv build --wheel` still carries 258 modules plus
     py.typed with 0 missing.
  2. the entry point was named `strelton`, so a conftest declaring
     `pytest_plugins = ["strelton.qa_plugin"]` raised at startup. Renamed to
     `strelton.qa_plugin`, pytest's own de-dup key: `import_plugin` returns
     early when `get_plugin(modname)` is set. Old name raises the ValueError,
     new name imports clean, and a real pytest run in an editable venv no
     longer crashes at conftest load.
  tests/test_packaging_wheel_contents.py now guards the include list, the
  sources mapping, the editable dev-mode invariant and the entry point name
  (7 tests; 4 are new). ADR 0077 corrected.

- TASK-009 (2026-12-22 07:58Z): celery task events carried
  `state="ok"` while `status="error"`, so a crashed task looked healthy to
  anything grouping on `state`. `CeleryInstrumentation.after` now derives
  FAILURE from an error and both wrappers pass SUCCESS, so `state` always uses
  Celery's vocabulary. New tests/test_celery_task_state.py (3 tests, all failed
  before the fix); the `celery` drill now asserts both fields and passes
  against the real library (`uv run --with celery python3 -m drillkit celery`,
  PASS 545.7 ms).
- TASK-006 NOT REPRODUCED (2026-12-22 07:52Z): the flaky cross-process trace
  test passed 15 consecutive repeats, passed after test_phase1_integrations.py,
  and the full suite was green (541 passed, 61 skipped, 255 s). See BLOCKED
  B-002 for the commands and the two remaining hypotheses.
- Baseline: upstream v1.6.7.
- BUG-1 fixed: redaction no longer turns identifiers into [Filtered].
- BUG-2 fixed: unhandled framework errors are handled=false; every
  exception value carries {type, handled, exception_id}.
- BUG-3 fixed: frames carry context_line/pre_context/post_context by
  default, redacted, cached, opt-out allow_source_context=False.
- BUG-4 fixed: request fields no longer duplicated at event top level.
- Django capture fixed for every entry point (test client, runserver).
- Exception type is module.ClassName, no <locals> noise.
- asyncio: every loop created after init is hooked, so asyncio.run()
  callbacks and task callbacks are no longer silently lost.
- threading: a rethrown thread exception produced 2 events; _emit now marks
  the exception, so one exception object yields one event.
- TASK-007 DONE (this run): the scorecard now evaluates max_capture_ms. The
  runner times the SDK capture call itself (capture_exception), NOT
  sys.excepthook, because excepthook also prints the traceback to stderr
  (a 5 MB message showed 176 ms of printing, not capture). New
  `bounded_time` check in score.py plus tests/test_scorecard_timing_check.py.
  Result: strelton 2/2 (deep 12-14 ms, huge 1-3 ms), sentry-sdk 1/2 (a
  400-frame stack blocks the host ~90 ms). Strelton is now 0 failing cases.

## Current scorecard (see env recipe below to run)
Regenerated 2026-12-22T08:45Z. No regression: strelton 43/43 captured,
43/43 type, 43/43 source, 43/43 secret, 0.3us overhead, 0.4kB peak.
Sentry 42/43, 38/43, 41/43, 34/42, 521.7us, 19.3kB.

| check | strelton | sentry-sdk |
|---|---|---|
| captured | 43/43 | 42/43 |
| type | 43/43 | 38/43 |
| stack | 43/43 | 41/43 |
| source | 43/43 | 41/43 |
| context | 23/23 | 18/23 |
| no_secret | 43/43 | 34/42 |
| group stable | 3/3 | 3/3 |
| capture bounded (<= max_capture_ms) | 2/2 | 1/2 |
| capture us | 0.3 | 532.0 |
| peak kB | 0.4 | 18.2 |

Caveat: the 0.3us figure is the enqueue cost; Strelton serialises on a
worker thread while sentry-sdk serialises inside capture_exception. Do not
quote it as a like-for-like win without measuring end-to-end flush cost.
The `bounded_time` figure IS a fair host-block comparison: both SDKs are
timed on their capture_exception call.

- TASK-005 DONE (this run): the package is now proven from an installed wheel
  in a clean venv. `uv build --wheel packages/strelton` -> 264 files, and a
  byte-for-byte comparison against the source tree showed 0 missing and 0
  extra. Installed into /tmp/clean with flask/fastapi/django/celery/httpx/
  requests; `strelton`, `strelton-run`, `python -m strelton`, all three
  entry points (console_scripts x2 + pytest11) and py.typed are present.
  9 representative scorecard cases run against the INSTALLED copy (plain,
  flask x2, fastapi, django, celery, stress x2) return events and pass every
  scorecard check, capture_ms 8.8 ms on stress_deep. New switch
  `STRELTON_SCORECARD_INSTALLED=1` makes score.py drop PYTHONPATH so the same
  suite can be re-run against an installed copy (`child_env`).
  New checks: tools/wheel_audit.py now fails when a source file is absent
  from the wheel (verified against a deliberately broken wheel), and
  tests/test_packaging_wheel_contents.py asserts every package entry is in
  hatch force-include so a new top-level module can never be silently
  dropped from the wheel again.

## Exact next step
0. FIRST: run `bash tools/verify.sh` on the tree at 8c219d7. The full gate was
   green at 565 passed / 61 skipped on its parent commit, but the mechanism
   label fix and the `pool-capture` drill landed after that and were verified
   only by targeted checks (tests, drill, ruff, conformance, mypy). Record the
   number in SCORES.md.
BACKLOG #2 is closed but it exposed two follow-ups, in this order:
1. BACKLOG #2b (same class of data loss): a `multiprocessing.Pool` worker that
   raises is still invisible to the child (Pool pickles the exception instead
   of raising out of `run`), so only the parent re-raise is captured and the
   child's real frames are lost. Decide whether to wrap
   `multiprocessing.pool.worker` the same way, and measure it first with a
   probe like /tmp/probe/p3.py (currently 0 events in the child).
2. BACKLOG #7: audit the remaining task-like drills (queues, orchestration,
   schedulers, jobs) so each one asserts an event's `state` on the failure
   path and not only `status` - that gap is why the celery state/status split
   survived three runs.

Also open: the 5 MB end-to-end flush timing (BACKLOG #3) and pure-lowercase
secrets with no digits/separators (BACKLOG #4).

## Parallel run, TASK-012 (2026-12-22T08:52Z): pool task errors
- The two runs split BACKLOG #2. This run added `mp_app` (scorecard) with the
  pool-worker case, plus `install_pool_capture` in `strelton.runtime.process`:
  `multiprocessing.pool.worker` ships a task exception over the pool pipe to
  an AsyncResult, so no hook ever sees it. The wrapper is a picklable
  `_CapturedTask` installed through a `_taskqueue` proxy on `Pool.__init__`;
  it captures, flushes and re-raises, and handles the 3.13 batched
  `(taskseq, marker)` shape (list or generator) and the plain 5-tuple.
  Measured before: `events: []` for BOTH strelton and sentry-sdk. After:
  strelton 1 event, sentry-sdk 0. Tests: tests/test_pool_capture.py (4).
  Both `process_app` (fork child crash) and `mp_app` (pool worker) now run in
  the scorecard; APPS carries both.
- GATE IS RED on one test: `tests/test_ultimate.py::test_sigint_flushes_queued_event`.
  Four consecutive full-suite runs failed only on it (556-561 passed, 61
  skipped, 1 failed); it passes alone in 1.2-1.5 s. A first attempt
  (f363692) replaced the fixed 0.3 s sleep with a readiness marker the child
  writes after `capture_message`; the fourth run proves the marker IS
  reached and the child still does not exit after SIGINT, so that hypothesis
  was wrong. This is the highest-priority item for the next run - see
  BLOCKED B-003 for the bisect plan. Everything else is green: ruff, mypy
  (258 files), conformance, 561 tests.

## Scorecard 2026-12-22T10:20Z (run in an existing conversation, quota blocked new sandboxes)
- strelton: captured 49/49, type 49/49, source 49/49, secret 49/49, overhead 0.3us, peak 0.4kB
- sentry:   captured 46/49, type 42/49, source 45/49, secret 38/46, overhead 531.1us, peak 22.7kB
- Both process_app and mp_app present, 0 failing cases. Step 2 of the merged list is DONE.

## Exact next step (merged)
1. DONE 2026-12-22T10:05Z: `bash tools/verify.sh` on 40112c06 is green,
   568 passed, 56 skipped, EXIT=0, run inside an existing conversation
   because the account daily sandbox limit blocks new automation sandboxes. If
   `test_sigint_flushes_queued_event` fails again, apply B-003's fix: the
   child prints a readiness marker after `capture_message` and the parent
   waits for it instead of sleeping 0.3 s.
2. Regenerate the scorecard (recipe below) with BOTH `process_app` and
   `mp_app` present: expect strelton 49/49 captured, 0 failing cases.
3. BACKLOG #7: audit the remaining task-like drills (queues, orchestration,
   schedulers, jobs) so each asserts `state` on the failure path too.


## Scorecard env recipe (IMPORTANT)
Do NOT pre-create a `.venv` with sentry-sdk and then let `uv run` overlay a
different opentelemetry. Run the scorecard in one consistent resolver:
  cd /workspace/work && PYTHONPATH=packages uv run --with sentry-sdk \
    --with flask --with fastapi --with django --with celery --with httpx \
    --with requests python .agent/scorecard/score.py

## Run protocol (see agent.md R-0)
0. FIRST acquire the remote lock: `python3 tools/lock.py acquire --note "<task>"`
   (stale after 12 min; refresh while working, release at shutdown).
1. `bash tools/loop.sh` prints git state, lock, STATE, VERDICT and BACKLOG.
   `bash tools/loop.sh gate` and `bash tools/loop.sh score` run the gate and
   the scorecard.
2. Shutdown: green gate, memory updated, committed, pushed, lock removed.

## Environment
- Python 3.13.15. Gate: `bash tools/verify.sh` (~4.5 min) uses `uv run --with`.
- Use `PYTHONPATH=packages` for probes.
- `mp_app` needs `SCORECARD_SDK` in the environment; `runner.py` sets it, so
  run mp cases through the runner, not directly.
