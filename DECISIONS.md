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

## D26 — Keep GIL-hostile work off the capture thread
The 17-20 ms p99 came from capture-thread work that released the GIL (zlib
compaction, os.stat per frame): with four worker threads busy redacting, the
capture thread waited a switch interval to get scheduled again. Fixes chosen
were the ones that remove or bound that wait:
- queue compaction in `auto` mode now emits marker+JSON instead of zlib; the
  C encoder holds the GIL so we never wait for it
- source lines are cached with a 1 s recheck instead of a stat per frame
- workers release the interpreter between finalized events and between
  dequeued events, so capture never inherits a 25-event redaction burst
Evidence: capture p99 17.3 -> 2.10 ms (repeat) and 1.43 ms (unique) while
mean fell to 0.43/0.29 ms; sentry is 2.16/0.80 ms.

## D27 — Two perf scenarios, 1000 samples, medians of three runs
A 300-sample p99 is three data points; the earlier "17 vs 2 ms" claim was
mostly sampling noise. The arena now runs repeat and unique payloads at 1000
iterations, three samples each, and reports both rows. Unique payloads exist
because the redaction cache makes repeated identical events unrepresentative.

## D28 — HTTP scenario in the arena, and what it exposed
Both SDKs scored 0% on `request` because nothing in the arena served HTTP. Added a
flask scenario (view raises a planted exception, in-process test client, both SDKs
auto-instrument flask) and a section H. It immediately showed strelton shipped
method+headers but no `url` and no `query_string` where sentry ships both. Fixed in
`integrations/frameworks.py`: url is taken from `request.url` / `build_absolute_uri` /
`base_url` / WSGI environ, and its query is replaced with the scrubbed query so the
url cannot carry an unredacted token.

## D29 — Open divergence: one extra request event per HTTP request
Section H also shows strelton sending 2 events for one failing request (the exception
plus a `type: request` telemetry event) where sentry sends 1. That is 2x quota on any
HTTP error and a wire-size loss. Not changed in this cycle: the request event is a
feature with its own semantics, and flipping the default needs a config flag plus
test updates. Logged in NEXT.md as the next parity item.

## D30 — Request telemetry is opt-in, and one failure sends one event
D29's divergence is closed. The per-request `type: request` event is now emitted only
when `request_events` is on (init option or `STRELTON_REQUEST_EVENTS`), and only for
auto-instrumented middleware — a middleware constructed with an explicit `handler`
keeps emitting it, since that handler asked for raw telemetry. Lifecycle events
(`lifespan`, shutdown) are never gated: they are not per-request quota.

Two supporting fixes were needed to actually reach parity:
- `frameworks_auto` builds its middleware with a private handler, so "handler is not
  None" was the wrong test for "user asked for it". The middleware now records the
  `auto` flag and the gate consults it.
- `report_exception` marked the exception only after a successful capture, so a second
  hook firing before the mark could double-report. It now marks before sending.

Arena section H after the change: strelton 1 event vs sentry 1 event, with url, method,
headers and query all carried on the exception event itself. Wire cost of the 97-event
sweep stayed at 34KB vs sentry's 172KB.
