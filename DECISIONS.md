- 2026-12-23: 10-worker message p99 tail (11ms) is documented in the benchmark
  doc but I am not deep-profiling it now: p50 is unaffected and it stays ~3x
  below sentry's 31.8ms p99. Revisit only if it grows or approaches baseline.
- 2026-12-23: Do not "fix" strelton-workspace pyproject 1.5.8 to 1.6.7; it is a
  separate monorepo meta-version. The SDK version lives in the package
  pyproject/__init__ (1.6.7). Changing it could break release tooling.
- 2026-12-23: Redaction coverage audit (T8) is effectively satisfied: 20+ token
  families, webhooks, structural key/value, entropy and PII rules all have
  positive + false-positive tests. Freeze new families unless a distinct
  high-value one appears; shift to hardening invariants (idempotency, perf).
- 2026-12-23: README edits must be mirrored to packages/strelton/README.md;
  tools/claims.py enforces byte-equality between the two.
- 2026-12-23: the sigint test failure across rounds 3-7 was an artifact of
  running pytest as a background shell job (SIGINT=SIG_IGN inherited across
  exec; product honours ignored SIGINT by design). Fixed in the test by
  resetting SIGINT in the child; do not treat as product flake.
- 2026-12-23: generated benchmark artifacts from ad-hoc bench_gate runs
  (docs/benchmarks.md, history.jsonl, latest.json) are reverted, not committed,
  to avoid polluting release history with container-local numbers.
