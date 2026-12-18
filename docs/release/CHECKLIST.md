# Release checklist

This is the owner-facing checklist for a Strelton SDK release. The automated
parts are enforced by CI; the human sign-off fields are deliberately explicit.

## 1. Freeze and identify

- [ ] Choose a PEP 440 version. Release candidates use `X.Y.ZrcN`.
- [ ] Confirm the version in `packages/strelton/__init__.py`,
      `packages/strelton/pyproject.toml`, `uv.lock` and
      `tools/drillkit/drills.py` is identical.
- [ ] Add a `## [X.Y.Z]` section to `CHANGELOG.md` with user-visible changes.
- [ ] Confirm `docs/release/PROVENANCE.md`, `SBOM.json` and `SIZE.md` are
      regenerated from the candidate artifacts.

## 2. Machine gates

Run these from a clean checkout of the release commit:

```bash
python tools/release_checklist.py --version X.Y.ZrcN --require-clean
python tools/secret_scan.py
python tools/conformance.py packages tools
python tools/bench_gate.py --events 2000 --cold-runs 5 --workers 10
python -m pytest -q
python tools/release_gate.py --version X.Y.ZrcN --artifacts dist --require-clean
python tools/wheel_audit.py dist/*.whl
python -m twine check dist/*
```

- [ ] All commands pass.
- [ ] The stage 1, stage 2, stage 3, stage 4 and stage 5 CI jobs are green on the same commit.
- [ ] No secret scan finding is open.
- [ ] The benchmark history entry for the candidate is attached to the CI run.

## 3. Release candidate on TestPyPI

- [ ] Run the `release-candidate` GitHub Actions workflow with the candidate
      version and `publish=testpypi`.
- [ ] Install from TestPyPI in a clean environment using
      [CANARY.md](CANARY.md).
- [ ] Exercise capture, flush, close and `strelton verify` in the clean
      environment.
- [ ] Confirm the GitHub pre-release contains the wheel, sdist and
      `SHA256SUMS`.

## 4. Canary rollout

- [ ] Announce the canary version in the release discussion with the exact
      install command.
- [ ] Keep the canary open for at least seven days for SDK releases.
- [ ] Watch error-free delivery, drop reasons, flush failures, import time and
      memory for canary users.
- [ ] Record the canary decision in the release issue: promote, hold or roll
      back.

## 5. Promote to stable

- [ ] Run `release-candidate` with `publish=pypi` only after the canary is
      accepted.
- [ ] Tag the release commit `vX.Y.Z` and sign the checksums with the
      `sign-release` workflow.
- [ ] Publish the GitHub release with `tools/release_notes.py`.
- [ ] Update the status page and release calendar.
- [ ] Post the migration notes and benchmark link.

## 6. Rollback and yank

Follow [ROLLBACK.md](ROLLBACK.md). A bad release is yanked, not deleted. The
previous stable version stays installable and receives a patch release.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Release owner | | | |
| SDK maintainer | | | |
| Security reviewer | | | |
