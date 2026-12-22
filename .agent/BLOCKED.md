# BLOCKED

## B-001 No write credential for github.com/strelton/py: runs cannot keep their work
Evidence, run 2026-12-22 06:55Z:
- `git ls-remote https://github.com/strelton/py` succeeds, so the repository is
  world readable and a sandbox can clone it.
- `git push --dry-run origin HEAD:refs/heads/automation/loop` stops at
  `Username for 'https://github.com':`, and `gh auth status` reports no login.
  No GITHUB_TOKEN exists in this environment.
Impact: an automation run gets its own sandbox, clones the pushed state of the
repository, commits locally and is destroyed. Nothing it produces reaches the
owner's workspace or GitHub, and its `.agent/` memory resets on every run,
because the local commits holding that memory were never pushed.
Workaround in place: every run writes `git format-patch` output plus a summary
into the run output, so the work is at least readable in the run transcript,
and the prompt states plainly when work is sandbox-local. The loop stays
correct, but it is not yet cumulative.
Update 2026-12-22 07:30Z, partially unblocked:
- A token for the account `amanjk293` was supplied. It has `repo` scope but
  only `pull` permission on `strelton/py`, so it cannot push there and that
  account owns no other repository.
- Created `github.com/amanjk293/strelton-py-progress` (public) and pushed
  `master` to its `main` and `automation/loop`. Public so that reads work
  anonymously even when the token is missing; only pushes need the token.
- `tools/push_progress.sh` pushes HEAD to both branches using `$GITHUB_TOKEN`
  from the environment, never printing it.
Remaining dependency: the automation sandbox must receive `GITHUB_TOKEN`. Add
it as a secret in the Agent Canvas settings; until then runs can clone and read
progress but cannot push, and they will say so in their summary.

Nothing blocked yet.

Format: item | what is missing | what would unblock it | what was tried.

## B-002 Cross-process trace test reported flaky, not reproducible here
The 2026-12-22 06:xx run recorded
tests/test_trace_cross_service.py::test_trace_context_survives_a_real_cross_process_http_request
failing inside the full suite while passing alone, and asked the next run to
bisect for the polluting module. Attempted 2026-12-22 07:52Z, no repro:
- file alone: `PYTHONPATH=packages:. uv run --with pytest --with requests
  --with httpx pytest -q tests/test_trace_cross_service.py` -> 3 passed; 15
  consecutive repeats all 3 passed.
- `pytest -q tests/test_phase1_integrations.py tests/test_trace_cross_service.py`
  -> 16 passed.
- Full suite, the verify.sh extras (pytest, requests, httpx, flask, bottle,
  fastapi): 541 passed, 61 skipped in 255 s, exit 0.
Hypotheses if it returns: the child server's `strelton.flush(5.0)` can expire
under heavy host load and leave `record["events"]` empty; or the parent's
`_request` times out. Both would fail the "events == ['server-handler']"
assertion. To retry, run the full suite twice with `-p no:randomly` under CPU
load and capture the assertion text, not just the test name. Do not weaken the
assertion; the test guards real cross-process trace propagation.
