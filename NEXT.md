# NEXT.md

Ordered by user harm. Never make a check easier; only keep a change if something
measurably improves and nothing gets worse.

1. Async/thread unhandled capture: asyncio task exception handler + threading.excepthook;
   add to scorecard with planted async failures.
2. Real-server overhead: run uvicorn/gunicorn in a subprocess and measure end-to-end
   latency + memory for Strelton vs sentry-sdk.
3. Breadcrumbs/spans/logs/metrics: add span + structured log capture, compare parity.
4. Web UI + local server: minimal event viewer over MemoryTransport/FileTransport.
5. Docs: per-integration quickstarts; DSN-less local mode explained.

## Real repo next
- Run full `bash tools/verify.sh` (mypy gate) on redaction/platform-tokens.
- Add the new token families to tools/drills/redaction_drill.py vectors.
- Evaluate OpenAI/Telegram token families with a false-positive review first.
- DONE 2026-12-23: redaction drill now proves glpat-/npm_/SG./sk-ant-/hf_ families.

## Every turn
- First run `bash .agent/ensure_pipeline.sh` so the never-idle driver stays up.
- DONE 2026-12-23: OpenAI `sk-` token family (16f841ef).
- TODO: confirm full pytest green; then evaluate Telegram bot-token family.
- DONE: claims refresh committed (b4351e75); claims test passes.
- TODO: confirm round-2 full pytest green; re-run sigint under load if it flakes.
- NEXT WAKE: read /tmp/base_full.log. If base also fails sigint under the full
  suite, it is pre-existing/environmental; document it and move on to Telegram
  token family. If base passes, dig into the ordering interaction.
- DONE: Telegram bot-token family (4966c604).
- TODO: confirm /tmp/mypy2.log clean and /tmp/base_full.log sigint outcome.
- TODO next increment: redact Discord and Slack incoming-webhook URLs (path
  tokens are secrets not caught by userinfo/entropy rules), with tests + drill.
- DONE: Discord + Slack webhook URLs (742e3e58).
- TODO: audit redaction coverage against a common leak corpus; then add the
  most distinctive remaining prefixed families (Shopify shpat_/shpss_, GitLab
  glptt-, Linear lin_api_) OR pivot to the sentry-sdk benchmark comparison.
- DONE: Shopify/GitLab-trigger/Linear families (b47c451c).
- TODO: confirm /tmp/mypy3.log; then inspect tools/ for a sentry-sdk benchmark
  harness (run compare if present), else design an overhead micro-benchmark
  reporting p50/p99 redaction cost.
- DONE: sentry capture-overhead comparison + dated doc (899e6a7a).
- TODO: run tools/benchmark.py --mode memory to compare RSS, record it; then
  investigate the 10-worker message p99 tail (11ms) for lock/GC contention.
- DONE: memory comparison recorded (1c16121c).
- TODO: confirm round-3 full pytest; then investigate 10-worker message p99 tail.
- TODO: investigate why strelton.__version__ reports 1.6.7 while repo is 1.6.8
  (possible stale fallback); fix if it is a metadata bug, with a guard test.
- DONE: version metadata audit + doc correction (4d190686).
- TODO: test harder — run tools/bench_gate.py and tools/release_quality_gate.py;
  investigate any failure they surface.
- DONE: bench_gate + release_quality_gate + items_audit + edge_catalog all pass.
- TODO: confirm ultimate_loop; then add distinctive prefixed families: Vault
  (hvs./hvb.), Doppler (dp.pt.), Postman (PMAK-), PlanetScale (pscale_tkn_),
  Supabase (sbp_).
- DONE: ultimate_loop 3 cycles passed.
- IN PROGRESS: add Vault (hvs./hvb./hvr.), Doppler (dp.st./pt./ct.), Postman
  (PMAK-), PlanetScale (pscale_tkn_/pw_/oauth_), Supabase (sbp_) families.
- DONE: Vault/Doppler/Postman/PlanetScale/Supabase families (f910f398).
- TODO: add a lookalike/truncated-prefix false-positive test for the new
  families (e.g. 'sbp_short', 'PMAK', 'pscale_', 'hvs' without dot) and confirm
  mypy4.
- DONE: lookalike guard (8976b05a).
- TODO: run tools/fuzz_loop.py and tools/privacy_audit.py; investigate failures.
- DONE: fuzz_loop (5 iters) + privacy_audit pass.
- TODO: add distinctive families DigitalOcean (dop_v1_), Terraform (atlasv1.),
  Pulumi (pul-), Mailgun (key-, lookbehind), Twilio (SK+32hex, anchored).
- DONE: DO/Terraform/Pulumi/Mailgun/Twilio families (d2725544).
- TODO: re-run bench_gate to confirm the larger regex + 'SK' guard did not
  regress hot-path p50; extend lookalike test to the new families.
- DONE: post-growth bench_gate confirms no regression.
- TODO: extend lookalike/truncated test to DO/Terraform/Pulumi/Mailgun/Twilio
  (monkey-, pul-, key- short, SK without 32 hex, dop_v1_ short, atlasv1. short).
- DONE: extended lookalike guard (1a5e09fd).
- TODO: add idempotency invariant test: redact(redact(x)) == redact(x) over the
  full SECRETS corpus and nested structures.
- DONE: idempotency invariant test (9f31f0e6).
- TODO: add a ReDoS/perf guard test: redact ~200KB adversarial prefix runs
  (key-/sk-/hvs./atlasv1. repeated) within a <2s budget, asserting no
  catastrophic backtracking and no leak.
- DONE: ReDoS/perf guard (b5a6a985); also documented the 4096-char string cap.
- TODO: full pytest round 4 (/tmp/full_pytest4.log) to confirm no regression
  (~523 passed, only known sigint flake).
- DONE: full pytest round 4 (525 passed, only sigint flake).
- TODO: re-run release_quality_gate after the final redaction changes to confirm
  zero-loss/backpressure/accounting still pass with the larger regex.
- DONE: release gate re-run + fuzz_loop 10 iters, all pass.
- TODO: add a concise "Redaction coverage" summary to README listing the token
  families so users can see what is scrubbed (docs value; must pass secret-scan).
- DONE: README Privacy section + packaged mirror (fda8653d).
- TODO: add a threaded stress test (8 threads x ~200 captures of secret-bearing
  events) asserting zero secret leaks, balanced accounting, no exceptions.
- DONE: concurrency privacy test (49f14ec6).
- TODO: add a lifecycle/thread-leak test: after N init/close cycles the thread
  count returns to baseline (no leaked worker threads).
- DONE: lifecycle thread-leak test (66e9f61d).
- TODO: full pytest round 5 (/tmp/full_pytest5.log) to confirm no regression
  (~527 passed, only known sigint flake).
- DONE: full pytest round 5 (527 passed, only sigint test).
- TODO: root-cause test_sigint_flushes_queued_event (failed 5 rounds straight;
  may be deterministic in this container, not flaky). Read test, run standalone,
  capture the subprocess error, then fix or justify a targeted skip.
- DONE: sigint root cause + fix (a364d460); full suite 528 passed / 0 failed.
- TODO: consolidated gate sweep at a364d460 (bench_gate, items_audit,
  edge_catalog, ultimate_loop) to confirm all green with the test changes.
- DONE: consolidated gate sweep at a364d460 (all green).
- TODO: add a "testing gotcha" note to AGENTS.md: background shell jobs ignore
  SIGINT (SIG_IGN survives exec); run full pytest in the foreground or reset
  SIGINT in child scripts.
- DONE: AGENTS.md gotchas (75e57abd).
- TODO: run the canonical gate `bash tools/verify.sh` in the foreground at the
  tip (conformance, ruff, mypy, full pytest) and confirm PASS.
- DONE: canonical verify.sh PASS at 75e57abd.
- TODO: exercise the drill harness for privacy: `drillkit redaction` plus any
  related consent/filters drills, confirm pass and fix gaps.
- DONE: redaction/consent/filters drills PASS.
- TODO: widen the drill sweep: facade, accounting, contract, breadcrumbs, logs,
  metrics, exceptions, attachments; fix any gaps.
- DONE: fixed stale diskqueue purge assertion (fc2948d8).
- TODO: re-run the wider drill sweep (facade accounting contract breadcrumbs
  logs metrics attachments exception-groups) and confirm all PASS.
- DONE: wider drill sweep 8/8 PASS.
- TODO: run ALL drills (count via tools/drills/*_drill.py), triage failures into
  environment preconditions vs stale assertions, fix stale ones.
- DONE: all 119 drills green (aa81cb51); drill env recipe in STATE.
- TODO: document the drill-sweep environment recipe in AGENTS.md (dedicated
  venv + extra deps) so a full sweep is reproducible.
- DONE: drill-sweep recipe documented (1e62d2b1).
- TODO: run canonical `bash tools/verify.sh` at 1e62d2b1 to confirm the tip is
  fully green after the drill/doc changes.
- DONE: canonical verify.sh PASS at 1e62d2b1.
- TODO: widen fuzzing (fuzz_loop --iterations 25) and a heavier bench_gate
  (--events 3000) at the tip; file/fix anything found.
- DONE: fuzz 25 iters + 3000-event bench gate green.
- TODO: add a provider-token redaction corpus test (Stripe/GitHub/GitLab/Slack/
  AWS/GCP/Azure/Twilio/SendGrid/Datadog/OpenAI/Anthropic/HF/Supabase/DO/
  Heroku/Postmark/Shopify/Linear/Grafana/Sentry DSN) asserting no raw secret
  substring survives; fix redaction gaps found.
- DONE: provider token redaction corpus + patterns (ba98261e).
- TODO: probe URL-embedded credentials (postgres://user:pass@host, redis://,
  amqp://, mongodb+srv://) for redaction gaps; add patterns + corpus cases.
- DONE: JSON-in-text secret redaction (466f0d76).
- TODO: probe query-string/presigned-URL credential classes
  (X-Amz-Signature, X-Amz-Credential, sig=, SAS tokens, ?access_token=) for
  redaction gaps.
- DONE: presigned URL signature redaction (36b66ee4).
- TODO: redaction idempotence property (redact(redact(x)) == redact(x)) over
  the whole corpus, plus a max_scan truncation-boundary leak check (secret
  straddling the scan cut).
- DONE: redaction idempotence + truncation properties (b368f3d6).
- TODO: probe base64-wrapped secrets ("token=<base64>", base64 of URL creds)
  and multibyte UTF-8 token boundaries; then a capture-overhead comparison
  against sentry-sdk if installable offline.
- DONE: base64-wrapped secret detection (8842c123).
- TODO: base64url blobs ('-'/'_', no padding) and double-encoded base64;
  then capture-overhead comparison against sentry-sdk if installable offline.
- DONE: base64url blob decoding (5b15de60).
- TODO: fuzz redaction with random binary-ish blobs (crash/budget safety of
  _decode_blob), then measure capture overhead against sentry-sdk if it can be
  installed offline.
- DONE: redaction hostile-input fuzz (e062d4be).
- TODO: capture-overhead comparison against sentry-sdk (install into a scratch
  venv; compare capture latency/throughput with a discarding transport).
- DONE: sentry-sdk capture-overhead comparison + committed tool (02940ff1).
- TODO: next hardening probe — policy customization (deny_keys/allow_keys/
  patterns_add) interaction with the new base64 decode step, and confirm
  patterns_add is honoured on decoded content.
- DONE: policy-aware base64 decode (ba138653).
- TODO: probe allow_keys precedence inside decoded content (allow-listed keys
  should suppress masking) and check redaction of nested base64-in-JSON values.
- DONE: mapping-key redaction + allow_keys/base64 probes (a7d262c4).
- TODO: probe secret material in exception frame filenames/function names and
  in breadcrumb "data" structures; then look at redaction of keys with unicode
  identifiers.
- DONE: structural invariant sweep for safe keys + containers (b0162122).
- TODO: next probe area — redaction under concurrency/thread reuse (same
  Redactor instance shared across threads) and behaviour when the budget
  deadline expires mid-event (partial masking correctness).
- DONE: concurrency + budget expiry probes (b06c4915).
- TODO: probe redaction of very long single-token strings (>max_scan) with the
  token straddling the max_scan boundary, and serializer behaviour for
  non-UTF-8 surrogate pairs.
- DONE: scan-boundary truncation fix + surrogate probes (3e84c6e9).
- TODO: probe payload size accounting after redaction (does masking change the
  event-size gate/attachment split?), then check redaction of bytes-like
  buffer objects and memoryview inputs.
- DONE: buffer inputs + size accounting probe (74d605fa).
- TODO: probe redaction interaction with tags/contexts added via scope API
  (scope.set_tag with a secret) and with exception chaining (__cause__).
- DONE: set_tag / exception-chain redaction ordering (0dc2c83f).
- TODO: investigate why strelton.init(dsn=localhost) + before_send captured
  zero events (possible capture gate on transport reachability) — confirm
  whether it is a real bug in offline mode; then probe before_breadcrumb hook
  data for secrets.
- DONE: offline zero-events mystery + spool finalize ordering (41d7c3f4).
- TODO: probe before_breadcrumb hook (does it receive raw or redacted data?)
  and the at_exit flush finalization path end-to-end.
