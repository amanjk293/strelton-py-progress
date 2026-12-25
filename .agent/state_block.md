# State block

Gate: `bash tools/verify.sh` green at `ad9171f6` (2026-12-25 07:45) - secret-scan 0, items 173/173,
conformance 0/440 files, ruff clean, mypy clean over 258 files, pytest 852 passed / 82 skipped
(900/55 in the local venv), ultimate loop 3 cycles.

Scores: `/workspace/project/.agent/SCORES.md` is the single source for the arena narrative - thirteen
nine-target runs, strelton first on E, A2 coverage complete with sentry, no secrets leaked, D 0.89 MB,
A 27.2x, G 7 / 141 / 159 ms, H2 fifteen clean rows, newrelic skipped with a stated reason. This file
used to duplicate that prose and drifted; it now only points at it.

Decisions worth knowing before touching code: D84 mypy is clean and must stay so (annotate the protocol
honestly, do not silence), D85 comments and docstrings are forbidden everywhere by conformance and the
reasoning they carried lives in AGENTS.md's "Invariants that intentionally live here, not in the
source", D86 lint is clean repo-wide including tests and benchmarks.

Next: NEXT.md items 43-45.
