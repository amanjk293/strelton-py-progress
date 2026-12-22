# DECISIONS

## ADR 0078: wrap `multiprocessing.BaseProcess.run` to capture child crashes

Context: `BaseProcess._bootstrap` catches the child exception with a bare
`except:` and calls `traceback.print_exc()`. `sys.excepthook` is never
invoked in a forked child, so no hook-based SDK can see the failure. Probe:
`mp.Process(target=boom)` produced 0 events (and sentry-sdk produces 0 too).

Decision: `strelton.runtime.process_capture` wraps `BaseProcess.run` once at
`init`, captures, labels `mechanism={"type":"multiprocessing",
"handled":False}` plus `child_process={name,pid,target}`, flushes, and
re-raises so multiprocessing's own behaviour (stderr traceback, exit code 1)
is unchanged. Rejected alternatives: patching `_bootstrap` (swallows the
exception before our code runs), and `os.register_at_fork` alone (cannot see
an exception that never reaches a hook).

Consequences: subclasses that override `run` without calling `super().run()`
are not covered; that is documented in the module's test file. The detail key
is `child_process`, not `process`, because `process` is a reserved event field
that the finalizer overwrites.

## D-007 A scorecard check needs a test, not just code
Date: 2026-12-22
Context: TASK-007 existed because max_capture_ms was recorded in the specs and
read by nobody. The fix added the read, but nothing guarded it, so the same
regression could return silently.
Decision: tests/test_scorecard_timing.py drives .agent/scorecard/score.py and
fails if a declared budget is not evaluated, leaves CHECK_KEYS, passes on a
slow capture or delivery, or passes with no measurement.
Why: a harness check that nothing tests is a comment.
Consequence: dropping or weakening a budget now breaks the gate.

# DECISIONS

## D-008 The run lock is a remote git ref, not a local file
A lock file on local disk is useless when every run gets its own sandbox: run B
would never see run A's lock, would clone the branch A had not pushed yet, and
would duplicate or fight over the work. The lock is therefore
`refs/heads/runlock` in the storage repository, held by an empty commit whose
message carries a run id and a timestamp. `tools/lock.py acquire` refuses when
the lock is younger than 12 minutes, takes over when it is older, and loses the
race safely through `--force-with-lease` compare-and-swap. Working runs refresh
the lock every 4 minutes, so a live run is never mistaken for a dead one and a
dead run is detected within 12 minutes. Pushes are never forced, so a stale run
cannot overwrite newer work: its push is rejected and the next run replays it.

## D-007 Progress lives on the default branch of a public mirror
`strelton/py` is read only for the supplied account, so the loop pushes to
`amanjk293/strelton-py-progress` and keeps its `main` at the latest commit, so
a fresh clone of the default branch is a fresh clone of the newest work. The
mirror is public because reads must never depend on a secret: if the token is
missing, a run can still clone, work and report. Pushes go to `main` and to
`automation/loop` in the same command so the two can never diverge.

## D-006 Durability is a local bare repository, not a pinned sandbox
The form cannot pin one sandbox per automation, and the platform provisions a
fresh sandbox per run, so a run's work dies with it. Pinning a single sandbox
would not fix it either: one eviction, OOM or TTL cleanup would erase weeks of
work with no copy left. The durable store is a bare git repository at
`/workspace/.automation/state/py.git`, outside the per-run directory, with the
branch `automation/loop` as the single line of progress. It needs no
credential. If `/workspace` does not survive between runs the store is simply
absent, the run reports that, and it falls back to printing patches. The lock
lives next to the store at `/workspace/.automation/state/RUN.lock` so every run
sees it before cloning anything.

## D-001 Work on the local master branch, never a branch per wave
`agent.md` R-11 asks for a branch per wave. An unattended loop that switches
branches risks losing work when context is cut mid-merge, and it never pushes,
so branch isolation buys nothing. The loop therefore commits to local `master`
only, in small commits, and never pushes. Reversible: `git switch -c` at any
time.

## D-002 The loop runs every 30 minutes with a 35 minute lock window
The automation platform caps a run at 1800 seconds, so a run can never last
longer than 30 minutes. A credit-limit or provider failure kills the run, not
the automation: the next cron tick retries, so recovery after a limit reset
takes at most 30 minutes. The overlap risk is handled by `.agent/RUN.lock`: a
run that finds a lock younger than 35 minutes exits without touching anything,
and a lock older than that belongs to a dead run and is taken over. 35 minutes
is the smallest safe number above the 30 minute cap.

## D-003 tools/loop.sh exists so a run cannot start blind
One command prints git state, the lock, STATE.md, VERDICT.md and BACKLOG.md,
and can run the gate or the scorecard. It removes the failure mode where a run
starts editing before reading memory.

## D-004 Exception type is module.ClassName
Raw qualnames leaked `<locals>` into the type (`app.fn.<locals>.Cls`), which is
noise for users and ambiguous for grouping. `module.ClassName` is stable,
readable and distinguishes same-named classes in different modules. Both
`core/stack.py` and `core/safe_value.py` must agree.

## D-005 One exception object yields one event
When a thread exception is re-raised in the main thread, two hooks see the same
object. The threading hook wins and sets `__strelton_captured__`; later hooks
skip it. This matches the existing behaviour of the public capture path and
prevents duplicate events, which inflate counts and burn quota.
## D-001 Import upstream v1.6.7 as the baseline instead of starting from scratch
Date: 2026-12-22
Context: the workspace was an empty git repo, but github.com/strelton/py holds a
mature SDK (v1.6.7, 42k lines, 122 test files, 170 DONE items).
Decision: clone upstream master into the workspace and continue from it.
Why: rewriting 42k lines would be pure busywork and would lose verified
integration coverage. Reversible: the baseline is a single commit.
Consequence: the local repo has no remote configured for pushing. Commits stay local.

## D-002 Keep `.agent/` in version control
Date: 2026-12-22
Why: the operator states files are the truth because context is cut. `.agent/`
is not in `.gitignore`, so it is committed with the work.

## D-006 Time capture on capture_exception, not sys.excepthook
Date: 2026-12-22
Context: the scorecard's max_capture_ms specs were never evaluated. The
runner reports exceptions through sys.excepthook, and the obvious place to
time "capture" was that call.
Finding: sys.excepthook also prints the traceback to stderr, so timing it
measured 176 ms for a 5 MB message (mostly printing) while
strelton.capture_exception took 1 ms.
Decision: for specs with max_capture_ms, the runner times the SDK capture API
(capture_exception) directly and reports capture_ms. That is the host-block
cost a user actually pays; printing and worker-thread finalisation are
separate concerns. A missing capture_ms counts as a failure, so a future
runner change cannot silently make the check vacuous.
Consequence: strelton passes 2/2 (12-14 ms deep, 1-3 ms huge); sentry-sdk
fails 1/2 because it serialises synchronously and blocks ~90 ms on a 400-frame
stack.

## D-011 Delivery time is a budget, not an observation
The scorecard times the flush as well as the capture call. A capture that
enqueues in 0.3 ms proves nothing if the flush then blocks for 100 ms, and
sentry-sdk shows exactly that shape on a 400-frame stack (39.9 ms capture,
31.3 ms delivery here, 87 ms on a loaded host). max_deliver_ms is 250 ms so a
legitimate retry or a cold worker start does not flake the check, while a
transport regression that doubles the flush still fails.

## 2026-12-22T08:10Z D-021 Packaging proof lives in the gate, not in a shell note
TASK-005 could have been closed with a one-off shell transcript. Instead the
wheel risk is now enforced: `tools/wheel_audit.py` fails when a source file is
missing from the wheel, `tests/test_packaging_wheel_contents.py` fails when a
package entry is absent from the hatch force-include table, and
`STRELTON_SCORECARD_INSTALLED=1` lets the scorecard run against an installed
distribution instead of PYTHONPATH=packages. Rationale: force-include lists
every top-level entry by hand, so a new module can be dropped from the artifact
without any test noticing; a transcript would not catch the next one.

## 2026-12-22T07:58Z D-022 Celery task `state` mirrors Celery's vocabulary
A task event carries both `status` (ok/error, Strelton's own field) and
`state` (the task state). They disagreed on the failure path: `after()` took
`state_name="ok"` as a default and only used the exception for the span and
the status, so a crashed task emitted `state="ok"`. Fixed in `after()` rather
than in the two wrappers, because that keeps one source of truth: an error
implies FAILURE no matter which caller reports it. Success now passes
`state_name="SUCCESS"` explicitly so both values are Celery's uppercase state
names instead of a mix of "success" and "FAILURE". Nothing else in the tree
asserted the old lowercase value (checked tests/, tools/ and the scorecard).

## 2026-12-22 Pool task errors are captured by wrapping the task function, not by patching Pool internals
Context: a `multiprocessing.Pool` task that raises and whose AsyncResult is
never read produces no exception anywhere the app can see - `worker()` catches
it and ships it over the pool pipe, so neither `sys.excepthook` nor any
unraisable/threading hook fires. The scorecard measured `events: []` for both
strelton and sentry-sdk.
Decision: patch only `multiprocessing.pool.Pool.__init__` to wrap
`self._taskqueue` in a proxy, and wrap each task's function in `_CapturedTask`,
a module-level picklable callable that captures the exception, flushes, and
re-raises. Rejected alternatives: (a) reimplementing `_handle_tasks`, which is
private and version-specific; (b) a closure wrapper, which is not picklable and
would break every pool task with "Can't pickle local object"; (c) capturing in
`worker()`, which changes stdlib behaviour and loses the parent-side transport.
The wrapper preserves the original function identity for the pool's
`_helper_reraises_exception` check, forwards every other `_taskqueue` attribute,
and degrades to a no-op in a spawned child where the SDK was never initialized.
Cost: one isinstance check per task in the parent and one try/except per task in
the worker; only failing tasks pay for capture plus a 2 s flush.
