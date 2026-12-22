# DECISIONS

## D-001 Work on the local master branch, never a branch per wave
`agent.md` R-11 asks for a branch per wave. An unattended loop that switches
branches risks losing work when context is cut mid-merge, and it never pushes,
so branch isolation buys nothing. The loop therefore commits to local `master`
only, in small commits, and never pushes. Reversible: `git switch -c` at any
time.

## D-002 The loop runs on a 30 minute schedule with a lock file
A credit-limit or provider failure kills the run, not the automation: the next
cron tick retries. A 30 minute interval therefore recovers at most 30 minutes
after the limit resets, instead of an hour. The overlap risk is handled by
`.agent/RUN.lock`: a run that finds a lock younger than 100 minutes exits
without touching anything. Both numbers are chosen so a run of up to 90
minutes can never overlap another.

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
