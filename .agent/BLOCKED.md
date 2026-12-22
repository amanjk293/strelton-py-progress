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

## B-003 test_sigint_flushes_queued_event fails in the full suite, passes alone - OPEN
Evidence 2026-12-22 08:41Z and 08:47Z, two consecutive `bash tools/verify.sh`
runs after the pool-capture change:
`FAILED tests/test_ultimate.py::test_sigint_flushes_queued_event -
subprocess.TimeoutExpired` (child killed after 10 s), 556 passed, 61 skipped.
Alone the same test passes in 1.24 s. The gate at HEAD~1 (c1a85b3) was green,
but the test spawns a fresh interpreter that imports the modified package, so
HEAD~1 being green is not proof that the change is innocent either.
Mechanism: the test sleeps a fixed 0.3 s and then sends SIGINT. Under a
loaded machine the child is still inside `strelton.init` at that point, so
the signal can arrive before `_install_lifecycle_handlers` runs; the child
then never takes the flush-and-exit path and the parent times out.
Not caused by a swallowed KeyboardInterrupt: `_facade.py` has no
`except BaseException` or `suppress(BaseException)`.
Attempted fix in f363692, NOT sufficient: the child now writes a readiness
marker after `capture_message` and the parent waits for it before signalling.
Fourth full run (08:59Z, /tmp/gate6.log): 561 passed, 61 skipped, 1 failed,
and the traceback proves the marker WAS reached - `assert ready.exists()`
passed, the SIGINT was sent, and the child still did not exit within 10 s.
So the "signal arrives during init" hypothesis is WRONG. The child reaches
`time.sleep(30)` with the lifecycle handlers installed and then fails to
take the flush-and-exit path, or the signal is never handled at all.
Next run, in this order:
1. Reproduce by hand: run the child script with the same dsn against a
   local server, wait for the marker, send SIGINT, and watch whether it
   exits. Then bisect causality by stashing `install_pool_capture` (and, if
   needed, `install_process_capture`) out of `_init_impl` and rerunning the
   full suite; three full runs failed only on this test since the
   pool-capture change, and the earlier gate at c1a85b3 was green, so a
   regression from one of the two process-capture changes is likely.
2. Suspects to check: whether the pool patch's `register_import_callback`
   installs a meta_path finder whose loader runs during interpreter
   shutdown, and whether `flush(2.0)` inside a signal handler re-enters the
   transport when a worker thread is mid-batch.
Do not weaken the test: returncode != 0 and server.requests are the point.
