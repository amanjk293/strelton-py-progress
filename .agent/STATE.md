# STATE

Updated: 2026-12-22T06:20Z
Phase: A (perfect error events) -> B (frameworks) transition
Last good commit: 29f7ec2e (gate green: 529 passed, 55 skipped, EXIT=0)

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
- .agent/scorecard exists: 35 planted failures x 5 apps x 2 SDKs.

## Current scorecard (`.venv/bin/python .agent/scorecard/score.py`)
| check | strelton | sentry-sdk |
| captured | 35/35 | 35/35 |
| type | 35/35 | 33/35 |
| stack | 35/35 | 35/35 |
| source | 35/35 | 35/35 |
| context | 23/23 | 18/23 |
| no_secret | 35/35 | 28/35 |
| group stable | 3/3 | 3/3 |
| capture us | 0.3 | 523.4 |
| peak kB | 0.4 | 15.7 |

Caveat: the 0.3us figure is the enqueue cost; Strelton serialises on a
worker thread while sentry-sdk serialises inside capture_exception. Do not
quote it as a like-for-like win without measuring end-to-end flush cost.

## Exact next step
TASK-004: make the scorecard cover the failures it does not yet plant, in
this order (each needs a failing case first):
1. locals capture: with capture_locals=True and an allowlist, assert the
   allowed names arrive and unlisted ones do not.
2. breadcrumbs: assert 3 log records before the failure arrive in order.
3. nested exception chain: assert both values are present and linked.
4. BaseExceptionGroup / ExceptionGroup (3.11+): assert children survive.
5. asyncio task failure, threading failure, multiprocessing child failure.
6. huge payload (10 MB message), deeply nested chain (100 levels), 500
   frames: assert capture stays bounded and under 50 ms.

## Then
TASK-005: reinstall the package into a throwaway venv
(`uv venv /tmp/clean && uv pip install --python /tmp/clean/bin/python
packages/strelton`) and repeat a subset of the scorecard against the
INSTALLED copy, to prove packaging works outside PYTHONPATH.

TASK-006: flaky test tests/test_trace_cross_service.py fails in the full
suite, passes alone (order dependence). Find the leak between tests.

## Environment
- `.venv` (Python 3.13.15) has pytest/ruff/mypy/sentry-sdk/flask/fastapi/
  django/celery/httpx/requests but deliberately does NOT have strelton
  installed: its pytest11 entry point collides with tests/conftest.py and
  breaks the gate. Use `PYTHONPATH=packages` for probes.
- Full gate: `bash tools/verify.sh` (~4.5 min).
- Scorecard: `.venv/bin/python .agent/scorecard/score.py` (~4 min).
