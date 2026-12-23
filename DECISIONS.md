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

## D24 — Debug defaults now match sentry; measured, not assumed
Strelton's `init()` default sent no source lines, no locals, and no per-value
`mechanism`. The arena measured the cost: source 0%, handled 0% vs sentry 100%.
`recommended` profile already existed but as opt-in, so real users never got it.
Decision: source context + scrubbed locals are on by default (`strict`/`minimal`
still turn them off) and `mechanism` is emitted inside each exception value.
Evidence: `.agent/SCORES.md` B section went from 0%/0% to 100%/100% at a 6.9x
smaller wire size than sentry (23,960 vs 164,590 bytes).
Cost: p50 rose 0.12 -> 0.34 ms. Still 3.2x faster than sentry's 1.08 ms, so the
parity is bought at acceptable price; the p99 tail is tracked as E-gap.

## D25 — Entropy rule was masking identifier paths
`unhandled/ConnectionError`, `app.services/BillingService` were masked because
the plain-text guard only exempted lowercase slashed strings. Decision: treat
`sep`-joined segment sets as plain text when each segment is word-like
(case-transition ratio <= 0.35), keeping alternating-case tokens masked.
Coverage went 95/97 -> 97/97 in the arena; real secret patterns stay masked.
