# Changelog policy

Strelton follows Keep a Changelog and semantic versioning for the public SDK.

## Every user-visible change

- Add a line under `Unreleased` in `CHANGELOG.md`.
- Use one of: Added, Changed, Deprecated, Removed, Fixed, Security.
- Name the public API or behaviour, not the internal module.
- Include a migration note when behaviour changes.

## Releases

- `MAJOR` for removed or incompatible public APIs.
- `MINOR` for new public APIs and options.
- `PATCH` for fixes that keep the public API unchanged.

## What does not need an entry

- Internal refactors with no observable change.
- Test-only and CI-only changes.
- Documentation typo fixes.

## Review checklist

1. Does the entry describe what a user can now do or what changed for them?
2. Is there a test or a documented verification command?
3. Does the version bump match the change?
