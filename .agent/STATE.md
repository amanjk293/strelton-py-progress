# STATE

Updated: 2026-12-22T06:30Z
Phase: A (perfect error events) - known bugs
Last good commit: 398035c8 (BUG-1 + BUG-3 fixed, gate green)

## Done this session
- Imported upstream v1.6.7 as the baseline.
- Created `.agent/` memory + the perpetual hourly automation.
- BUG-1 FIXED: redaction no longer mangles identifiers (full_dispatch_request).
- BUG-3 FIXED: frames now carry context_line/pre_context/post_context by
  default, redacted, cached, opt-out via allow_source_context=False.
- Fixed the pre-existing mypy method-assign error that kept the gate red.

## Current task
TASK-002 BUG-2: exception `mechanism` is `{}` for every exception, so an
unhandled error is indistinguishable from a handled one. sentry-sdk emits
`{"type": "generic", "handled": <bool>, "exception_id": 0}`.

## Exact next step
1. Find where exception values are built (`grep -n mechanism
   packages/strelton/core/stack.py`).
2. Write a failing test in tests/test_known_bug_regressions.py:
   - explicit capture_exception -> handled is True
   - Flask 500 (framework caught) -> handled is False
   - mechanism type and exception_id present
3. Implement, run gate, commit.

Then TASK-003 BUG-4: request fields duplicated at top level and in
`request` (client_ip, headers, query).

## Environment
- Python 3.13.15, venv `.venv` (NOTE: `uv pip install -e packages/strelton`
  produces a NON-editable copy, so source edits are invisible to that
  install. Use `PYTHONPATH=packages` for probes, or reinstall.)
- pytest needs `-p no:strelton` when the package is installed, because the
  pytest11 entry point and tests/conftest.py both register strelton.qa_plugin.
- Gate: `bash tools/verify.sh`
