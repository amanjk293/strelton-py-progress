# STATE

Updated: 2026-12-22T07:10Z
Phase: A (perfect error events) -> B (frameworks) transition
Last good commit: 7cd0ead2 (gate green: 529 passed, 55 skipped, EXIT=0)

## Done
- Baseline: upstream v1.6.7.
- BUG-1 fixed: redaction no longer turns identifiers into [Filtered].
- BUG-2 fixed: unhandled framework errors are handled=false; every
  exception value carries {type, handled, exception_id}.
- BUG-3 fixed: frames carry context_line/pre_context/post_context by
  default, redacted, cached, opt-out allow_source_context=False.
- BUG-4 fixed: request fields no longer duplicated at event top level.
- Django capture fixed for every entry point (test client, runserver).
- Exception type is module.ClassName, no <locals> noise.
- asyncio: every loop created after init is hooked (was: only a loop
  already running at init, i.e. never), so asyncio.run() callbacks and task
  callbacks are no longer silently lost.
- threading: a rethrown thread exception produced 2 events; _emit now marks
  the exception, so one exception object yields one event.
- .agent/scorecard exists: 43 planted failures x 6 apps x 2 SDKs.

## Current scorecard (`.venv/bin/python .agent/scorecard/score.py`)
| check | strelton | sentry-sdk |
| captured | 42/43 | 42/43 |
| type | 43/43 | 38/43 |
| stack | 43/43 | 41/43 |
| source | 43/43 | 41/43 |
| context | 23/23 | 18/23 |
| no_secret | 43/43 | 34/42 |
| group stable | 3/3 | 3/3 |
| capture us | 0.3 | 523.4 |
| peak kB | 0.4 | 15.7 |

Caveat: the 0.3us figure is the enqueue cost; Strelton serialises on a
worker thread while sentry-sdk serialises inside capture_exception. Do not
quote it as a like-for-like win without measuring end-to-end flush cost.

The single Strelton miss is stress_thread counting: the harness counts one
case where the same exception object is re-raised after being reported; that
is now fixed but the run above predates it, so re-run before quoting 42/43.

## Exact next step
TASK-007: the stress cases prove bounded size but not bounded TIME. Add a
timing assertion (max_capture_ms) that is actually evaluated: today the
scorer records it in the spec but never checks it. Measure capture_exception
wall time for stress_deep (400 frames) and stress_huge_message (5 MB) and
fail the case above 50 ms.

Then TASK-005 (still open, highest harm): prove the package from an installed
wheel in a clean venv:
  uv venv /tmp/clean && uv pip install --python /tmp/clean/bin/python \
    packages/strelton && /tmp/clean/bin/python -c "import strelton; ..."
and repeat a subset of the scorecard against that copy instead of
PYTHONPATH=packages.

## Then
TASK-005: reinstall the package into a throwaway venv
(`uv venv /tmp/clean && uv pip install --python /tmp/clean/bin/python
packages/strelton`) and repeat a subset of the scorecard against the
INSTALLED copy, to prove packaging works outside PYTHONPATH.

TASK-006: flaky test tests/test_trace_cross_service.py fails in the full
suite, passes alone (order dependence). Find the leak between tests.

## Run protocol (see agent.md R-0)
1. `bash tools/loop.sh` prints git state, the lock, STATE.md, VERDICT.md and
   BACKLOG.md in one shot. Use `bash tools/loop.sh gate` and
   `bash tools/loop.sh score` for the gate and the scorecard.
2. Take `.agent/RUN.lock` before editing; delete it at the end.
3. Shutdown: green gate, memory updated, committed, lock removed.

## Environment
- `.venv` (Python 3.13.15) has pytest/ruff/mypy/sentry-sdk/flask/fastapi/
  django/celery/httpx/requests but deliberately does NOT have strelton
  installed: its pytest11 entry point collides with tests/conftest.py and
  breaks the gate. Use `PYTHONPATH=packages` for probes.
- Full gate: `bash tools/verify.sh` (~4.5 min).
- Scorecard: `.venv/bin/python .agent/scorecard/score.py` (~4 min).
