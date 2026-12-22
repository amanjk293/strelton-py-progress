# BACKLOG (ranked by user harm)

| # | Item | Evidence | Status |
|---|---|---|---|
| 0 | Duplicate work between concurrent runs: STEP 0 must acquire `refs/heads/runlock` via `tools/lock.py`, because a local lock file is invisible to the next sandbox (cost this run a full task) | ce80d418; this run pushed only after dropping 3 commits | todo |
| 1 | Package proven from an installed wheel | 264-file wheel, 0 missing; 9 cases pass against the installed copy | done 2026-12-22 |
| 2 | Flaky order-dependent test: tests/test_trace_cross_service.py::test_trace_context_survives_a_real_cross_process_http_request fails in full suite, passes alone | /tmp/suite.log | todo |
| 3 | `uv pip install -e packages/strelton` silently installs a stale NON-editable copy; the pytest11 entry point then collides with tests/conftest.py (`Plugin already registered`) and breaks the repo's own gate | observed twice | todo |
| 4 | Celery task event says state="ok" while status="error" | scorecard runner dump | todo |
| 5 | multiprocessing child failures, unraisable exceptions, fork safety not in the scorecard | scorecard covers threads and asyncio only | todo |
| 6 | Widen timing checks: add max_capture_ms to more cases and measure end-to-end flush time for the 5 MB message so worker-thread finalisation is bounded, not just the enqueue | TASK-007 only covers 2 cases and times capture_exception | todo |
| 7 | Independent review of every diff by a fresh subagent (VERDICT.md is maintainer-written for now) | mission requirement | todo |
| 8 | Pure-lowercase secrets with no digits/separators are never entropy-scanned | baseline probe unchanged | todo |
| 9 | Migration guide from Sentry, CLI, docs for new options (allow_source_context default changed) | allow_source_context default flipped to on | todo |
| 10 | Release gate never checked wheel completeness, so a release could ship a wheel silently missing modules | tools/release_gate.py:wheel_info audited py.typed, .pth and version only | FIXED 2026-12-22: wheel_info delegates to wheel_audit.source_names(); both directions tested |

## Done
- TASK-005: wheel install proven. `uv build --wheel packages/strelton` yields
  264 files with 0 missing/extra vs the source tree; installed into a clean
  venv the CLI, `python -m strelton`, `strelton-run`, all entry points and
  py.typed work, and 9 scorecard cases (all 6 apps) pass every check against
  the installed copy. score.py gained `child_env` + `STRELTON_SCORECARD_INSTALLED=1`
  so the suite can be pointed at an installed distribution; wheel_audit.py now
  fails on a source file missing from the wheel.
- TASK-007: max_capture_ms is now evaluated (bounded_time check in
  score.py; runner times capture_exception, not excepthook). Strelton 2/2,
  sentry-sdk 1/2 (blocks host ~90 ms on a 400-frame stack).
| 9 | Delivery (flush) time was never budgeted, so a transport regression could add 100 ms per event unseen | FIXED 2026-12-22: max_deliver_ms 250 ms, bounded_delivery check, sentry 31 ms vs strelton 0.27 ms on stress_deep | done |
