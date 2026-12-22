# STATE

Updated: 2026-12-22T05:45Z
Phase: A (perfect error events) -> verifying the four KNOWN BUGS
Last good commit: 80b49d95 (upstream v1.6.7, imported as the working baseline)

## Current task
TASK-001: Reproduce the four operator-reported known bugs against the real code
with executable tests, then fix them in priority order.

The four reported bugs:
1. Redaction turns long function names such as `full_dispatch_request` into
   `[Filtered]` in stack traces.
2. Unhandled Flask errors are marked `handled: true`.
3. Events have no source lines around frames by default.
4. Request fields are duplicated in the event.

## Exact next step
Write `.agent/bugs/check_known_bugs.py` that, for each of the four reports,
prints REPRODUCED or NOT-REPRODUCED with the observed value. Run it with the
workspace venv. Promote every REPRODUCED report into a failing pytest test in
`tests/`, fix the code, keep the test.

## Environment
- Python 3.13.15, uv 0.13.7, venv at `.venv` (uv pip install -e packages/strelton)
- Gate: `bash tools/verify.sh`
- Never push. Commit locally only.
