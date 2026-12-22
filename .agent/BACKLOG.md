# BACKLOG (ranked by user harm)

| # | Item | Evidence | Status |
|---|---|---|---|
| 0 | Duplicate work between concurrent runs. `tools/lock.py` now holds `refs/heads/runlock`, but it is advisory: this run held the lock from 07:51Z and a second run still pushed to the same base at 08:03Z, so the push was rejected and had to be rebased | ce80d418 (first collision, 08:15Z), 2e7a52a vs aa2a7d9 (second, 08:03Z), push rejected twice more at 08:53Z and 09:07Z, and two runs did BACKLOG 2b at the same time on 2026-12-22 | partial: the lock is acquired, but nothing enforces it. Next step is to make `tools/loop.sh`/push refuse when the lock holder is not this run id |
| 1 | `uv pip install -e` installed a stale NON-editable copy and the pytest11 entry point collided with tests/conftest.py | reproduced in throwaway venvs | done 2026-12-22: force-include replaced by include+sources+dev-mode-dirs; entry point named after its module; 7 packaging tests |
| 2 | multiprocessing child failures, unraisable exceptions, fork safety not in the scorecard | scorecard covered threads and asyncio only | done 2026-12-22 in two runs: `process_app` plants a child process crash, an unraisable `__del__` and a capture after `os.fork` (fixed `BaseProcess._bootstrap`, which never calls `sys.excepthook`); `mp_app` adds the pool worker case, which both SDKs lost because `multiprocessing.pool.worker` ships the error over the pool pipe instead of raising it (fixed by `install_pool_capture`). Pool case: strelton 1 event, sentry-sdk 0 |
| 3 | Widen timing checks: add max_capture_ms to more cases and measure end-to-end flush time for the 5 MB message so worker-thread finalisation is bounded, not just the enqueue | TASK-007 covers 2 cases and times capture_exception; delivery is now bounded separately | todo |
| 4 | Pure-lowercase secrets with no digits/separators are never entropy-scanned | baseline probe unchanged | todo |
| 5 | Independent review of every diff by a fresh subagent (VERDICT.md is maintainer-written for now) | mission requirement | todo |
| 6 | Migration guide from Sentry, CLI, docs for new options (allow_source_context default changed) | allow_source_context default flipped to on | todo |
| 7 | Every drill that asserts an event's `state` should assert it on the failure path too, not only `status` | the celery state/status split survived 3 runs because no test compared the two fields | partly done 2026-12-22: celery drill checks both; audit the other task-like drills |
| 8 | Package proven from an installed wheel | 264-file wheel, 0 missing; 9 cases pass against the installed copy | done 2026-12-22 |
| 9 | Celery task event says state="ok" while status="error" | scorecard runner dump | done 2026-12-22: `after()` derives FAILURE from an error; success emits SUCCESS |
| 10 | Release gate never checked wheel completeness, so a release could ship a wheel silently missing modules | tools/release_gate.py:wheel_info audited py.typed, .pth and version only | done 2026-12-22: wheel_info delegates to wheel_audit.source_names() |
| 12 | A `multiprocessing.Pool` task that raises without a retrieved result was silent: the pool stores the error in the AsyncResult and no hook ever sees it | `mp_app` scorecard case returned `events: []` for both SDKs; reproduced in /tmp/probe_pool.py | done 2026-12-22: `install_pool_capture` wraps pool task functions in a picklable `_CapturedTask`; 4 tests in tests/test_pool_capture.py |
| 11 | Flaky order-dependent test: tests/test_trace_cross_service.py::test_trace_context_survives_a_real_cross_process_http_request | /tmp/suite.log from an earlier run | NOT REPRODUCED 2026-12-22: full suite 541 passed / 61 skipped, 15 repeats green, green after test_phase1_integrations.py. See BLOCKED B-002 |

## Done
- TASK-011 (2026-12-22): the scorecard now plants the three ways a real
  service loses an error - a pool worker that raises, an unraisable `__del__`
  exception and a capture after fork (`mp_app`, 3 cases). Before the fix both
  SDKs reported `events: []` for the pool worker. `install_pool_capture` in
  `strelton.runtime.process` wraps every `Pool` task function in a picklable
  `_CapturedTask` that captures, flushes and re-raises, handling both the
  3.13 batched list/generator task shape and the plain 5-tuple. strelton now
  captures 3/3; sentry-sdk 2/3 (pool worker still silent).
- TASK-005: wheel install proven. `uv build --wheel packages/strelton` yields
  264 files with 0 missing/extra vs the source tree; installed into a clean
  venv the CLI, `python -m strelton`, `strelton-run`, all entry points and
  py.typed work, and 9 scorecard cases (all 6 apps) pass every check against
  the installed copy. score.py gained `child_env` + `STRELTON_SCORECARD_INSTALLED=1`
  so the suite can be pointed at an installed distribution; wheel_audit.py now
  fails on a source file missing from the wheel.
- TASK-007: max_capture_ms is now evaluated (bounded_time check in score.py;
  runner times capture_exception, not excepthook). Strelton 2/2, sentry-sdk
  1/2 (blocks host ~90 ms on a 400-frame stack).
- TASK-008 (2026-12-22): delivery (flush) time is bounded. max_deliver_ms
  250 ms, bounded_delivery check, sentry 31 ms vs strelton 0.27 ms on
  stress_deep.
- TASK-009 (2026-12-22): celery task events no longer say state="ok" with
  status="error". `CeleryInstrumentation.after` sets the state to FAILURE when
  an error is present, both wrappers emit SUCCESS on success, the celery drill
  asserts both fields, and tests/test_celery_task_state.py covers the three
  paths without needing celery installed.
