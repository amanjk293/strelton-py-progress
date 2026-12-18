# Rollback and yank policy

## Decision

The release owner may roll back a release when it causes data loss, a security
regression, an import failure, a sustained delivery failure or an unacceptable
performance regression. When in doubt, yank first and investigate second.

## Roll back users

1. Pin the previous known-good stable release:

   ```bash
   python -m pip install --upgrade "strelton==PREVIOUS_STABLE"
   ```

2. For an application, pin the same version in its lock file and redeploy.
3. Confirm the application imports and captures one event before closing the
   incident.

## Yank the bad release

Yank, do not delete. A yank keeps existing pins working while preventing new
installs from resolving the bad version.

- PyPI: use the release's "Yank" action in the project release management page.
- TestPyPI: delete the candidate only if it was never announced; otherwise
  yank it with the same process.
- GitHub: mark the release as a pre-release or edit the release notes with the
  rollback notice. Do not delete the tag.

Record the reason, the yanked version, the previous stable version and the
incident link in `CHANGELOG.md` under the next patch release.

## Fix forward

- Open a patch release branch from the last stable tag.
- Add the failing scenario as a regression test before the fix.
- Run the full release checklist again, including the delivery proof and
  benchmark gates.
- Publish a patch version. Do not reuse the yanked version number.

## Communication

- Update the status page and release issue within one hour of the decision.
- State the affected versions, the user action, the data impact and the next
  update time.
- Publish a post-mortem within five business days for data-loss or security
  incidents.
