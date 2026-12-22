# DECISIONS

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
