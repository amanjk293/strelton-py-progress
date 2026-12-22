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
Unblock: add a GitHub token with `repo` scope to the automation's secrets, or
push this branch once from a machine that has one. Then each run can fetch
`automation/loop` at startup and push to it at shutdown.

Nothing blocked yet.

Format: item | what is missing | what would unblock it | what was tried.
