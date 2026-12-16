# Migrate from Sentry in 15 minutes

1. Install Strelton: `pip install strelton`.
2. Preview the codemod: `strelton migrate from-sentry --root .`.
3. Apply it: `strelton migrate from-sentry --root . --write`.
4. Run `strelton verify` and `strelton doctor`.
5. Keep a Sentry-compatible DSN if you use a Sentry-compatible ingest.

The codemod rewrites `sentry_sdk` imports to
`strelton.compat.sentry_sdk`, maps common options and reports unsupported
options instead of silently dropping them. The compatibility layer exposes
`init`, `capture_*`, scopes, breadcrumbs, transactions, spans, `flush` and
`close`.

Differences: Strelton does not collect locals or source context unless you
select `profile="recommended"` or set the explicit allow flags.
