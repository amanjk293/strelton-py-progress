# Security cleanup — 2026-12-14

## Exposed token

`/workspace/.env` held a 40-character classic GitHub token with mode `0600`.
The file was outside the repository and is now removed.

The token must still be revoked and replaced by the owner. Rotation cannot be
completed from this sandbox because GitHub does not expose a self-service PAT
revocation endpoint without the account session or a replacement credential.
Rotate it at GitHub Settings → Developer settings → Personal access tokens,
then store the replacement in `.secrets/GITHUB_TOKEN` with:

```
printf '%s' "$NEW_TOKEN" | python3 tools/secret_manager.py set GITHUB_TOKEN
```

No token was found in tracked files, git remotes, git config, or the working
tree after the file was removed.

## Secret manager

`tools/secret_manager.py` was untracked and ignored by `.gitignore`; it was
never present in git history. The local runner was restored with:

- `list`, `exists`, `get`, `set`, `delete`, `doctor` and `run -- <command>`;
- `.secrets/` at mode `0700`;
- secret files at mode `0600`, written atomically;
- no secret values in process arguments or logs.

`run` exports every secret in `.secrets/` into the child environment, which
preserves the documented `GITHUB_TOKEN` push workflow.

## Unexplained tracked-file changes

At `2026-12-14T11:30:29Z`, immediately after `bash tools/verify.sh`, `git
status` showed `.gitignore` and `agent.md` modified. The diff:

- removed `.secrets/` and `/tools/secret_manager.py` from `.gitignore`;
- appended `.gitignore` to itself;
- removed the `## Secrets` section from `agent.md`.

At the same time `tools/secret_manager.py` disappeared and `.secrets/` was
absent. Neither file was tracked.

The event log shows no terminal command before the discovery that wrote those
files or removed the secret manager. The only related action was the restore at
`2026-12-14T11:30:38Z`:

```
git checkout -- .gitignore agent.md
```

No repository script writes `.gitignore` or `agent.md`. The pattern is
consistent with an external workspace cleanup or sanitisation process, not the
verification gate. The cause remains unproven. If it recurs, inspect host-level
automation, editor sessions, and any process that treats credential references
as removable.

## Current state

- `.gitignore` and `agent.md` match `HEAD`.
- `.secrets/` exists at mode `0700` and is empty.
- `tools/secret_manager.py` exists locally at mode `0700` and is ignored.
- `/workspace/.env` is gone.
- The exposed GitHub token was used to push the 1.4.1 branch and tag because
  no replacement credential was available. It must be revoked now.

## PyPI token

The 1.4.1 upload used the project-scoped PyPI token supplied earlier in the
conversation. That token is also exposed in the conversation history. Revoke it
after the PyPI trusted publisher is registered, then use OIDC for later
releases.
