# BACKLOG (ranked by user harm)

| # | Item | Evidence | Status |
|---|---|---|---|
| 1 | BUG-2 exception mechanism is `{}`: unhandled errors are not marked unhandled | `.venv/bin/python /tmp/check2.py` showed `mechanisms=[{}]` for a Flask 500 | in progress |
| 2 | BUG-4 request fields duplicated at top level and inside `request` (client_ip, headers, query) | same probe: `duplicated keys=['client_ip','headers','query']` | todo |
| 3 | Flaky order-dependent test: tests/test_trace_cross_service.py::test_trace_context_survives_a_real_cross_process_http_request fails in the full suite, passes alone | full-suite run /tmp/suite.log | todo |
| 4 | `uv pip install -e packages/strelton` silently installs a stale non-editable copy, so developers test old code | observed: site-packages copy ignored source edits | todo |
| 5 | pytest11 entry point collides with tests/conftest.py: installed package breaks the repo's own test run (`ValueError: Plugin already registered`) | observed at first pytest run | todo |
| 6 | No scorecard yet: 30+ planted failures across Django/Flask/FastAPI/Celery/plain script compared against sentry-sdk | mission requirement | todo |
| 7 | Fresh-subagent review of every diff | mission requirement | todo |
| 8 | Pure-lowercase secrets with no digits or separators are never entropy-scanned (pre-existing, low risk) | baseline probe `qwertyuiopasdfghjklzxcvbnm` unchanged | todo |
