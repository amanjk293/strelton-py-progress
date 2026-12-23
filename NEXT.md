# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.

## Gap queue (user harm order)
1. E — p99 17.3 ms vs sentry 2.19 ms while mean is at parity. Transport-side (dry_run clean).
   Next probe: instrument capture thread around finalize vs `queue.put`, then the worker loop
   (`_worker`/`_deliver_batch`/`_post_envelope`) looking for long GIL-holding C calls.
2. C — strelton leaks bare `-----BEGIN RSA PRIVATE KEY-----` header without newline body (sentry leaks 12).
3. B — `request` field 0% for both; wire request context for the http category.
4. A/E — perf scenario repeats one message, so the redaction cache flatters it. Add `perf_unique`
   with unique payloads and report both rows.
5. Arena Phase 1 breadth: wire rollbar, bugsnag, honeybadger, elastic-apm, ddtrace, newrelic, otel
   adapters+decoders; framework apps (Django/Flask/FastAPI/Celery/asyncio/Lambda); F reliability; G setup cost.

## How
- One gap per cycle: probe -> fix -> rerun `python3 -m benchmarks.arena.run strelton sentry` ->
  keep only if numbers improve and nothing else drops -> gate -> commit.
