# Trusted Publishing and PyPI Name Reservation

Status: tag-driven OIDC publishing. No long-lived PyPI token is stored in the
repository. The 1.4.1 upload used a project token because the PyPI trusted
publisher was not yet registered; the workflow then skipped the existing
version and completed the GitHub release. Register the trusted publisher
before the next version.

The 1.4.1 project token and the earlier GitHub token were both exposed in the
conversation history and must be revoked and replaced.

## PyPI names to reserve (Q-P1)

Primary distributions:

| Name | Purpose |
|---|---|
| `strelton` | core pure-Python wheel |
| `strelton-cli` | CLI and wizard |
| `strelton-local` | local development server |
| `strelton-speedups` | optional compiled accelerators |
| `strelton-importers` | migration helpers |

Defensive placeholders (recommended): `strelton-py`, `strelton-sdk`, `strelton-python`, `strelt0n`, `streltonn`, `strelto`, `stre1ton`.

Owner actions (cannot be done from the sandbox):

1. Create or confirm a PyPI organization account with 2FA.
2. Reserve each name above (publish a placeholder or use PyPI's name reservation flow).
3. Add a Trusted Publisher for each distribution: owner `strelton`, repository `py`, workflow `publish.yml`, environment `release`.
4. Do not create long-lived API tokens; OIDC trusted publishing only.
5. Create the `release` environment in the GitHub repository.

## Workflow

`.github/workflows/publish.yml` runs on a `v*` tag push, or manually with an
existing tag. It:

1. checks that the tag equals `v` plus the version in
   `packages/strelton/pyproject.toml`;
2. runs `bash tools/verify.sh`;
3. builds the wheel and sdist and runs `twine check`;
4. skips the PyPI upload when that version already exists, so a failed release
   step can be retried without republishing;
5. publishes with `pypa/gh-action-pypi-publish` through OIDC in the `release`
   environment when the version is new;
6. creates `SHA256SUMS` and attaches the wheel, sdist and checksums to the
   GitHub release, creating the release if needed.

A failed release step can be retried without republishing by re-running only
the failed `release` job. New versions still require a matching trusted
publisher on PyPI.

## Local release dry run (no publish)

```
bash tools/release_dry_run.sh
```

This builds the wheel with `uv build` and inspects its contents with `tools/wheel_audit.py`:

- `strelton/py.typed` must be present.
- No `test`, `spec` or `mock` name tokens.
- No `.pth` files (no install-time code).
- No secret patterns in packaged text files.

The dry run does not upload anything. Publishing stays behind the owner's release gate.
