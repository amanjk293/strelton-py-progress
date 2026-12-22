# BACKLOG (ranked by user harm)

| # | Item | Evidence | Status |
|---|---|---|---|
| 1 | max_capture_ms is recorded in the spec but never evaluated, so "bounded" means size only, not time | score.py checks max_event_bytes but not max_capture_ms | in progress |
| 2 | Package never proven from an installed wheel in a clean venv; all probes use PYTHONPATH=packages | STATE environment note | todo |
| 3 | Flaky order-dependent test: tests/test_trace_cross_service.py::test_trace_context_survives_a_real_cross_process_http_request fails in full suite, passes alone | /tmp/suite.log | todo |
| 4 | `uv pip install -e packages/strelton` silently installs a stale NON-editable copy; the pytest11 entry point then collides with tests/conftest.py (`Plugin already registered`) and breaks the repo's own gate | observed twice | todo |
| 5 | Celery task event says state="ok" while status="error" | scorecard runner dump | todo |
| 5b | multiprocessing child failures, unraisable exceptions, fork safety not in the scorecard | scorecard covers threads and asyncio only | todo |
| 6 | Independent review of every diff by a fresh subagent (VERDICT.md is maintainer-written for now) | mission requirement | todo |
| 7 | Pure-lowercase secrets with no digits/separators are never entropy-scanned | baseline probe unchanged | todo |
| 8 | Migration guide from Sentry, CLI, docs for new options (allow_source_context default changed) | allow_source_context default flipped to on | todo |
