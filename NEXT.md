# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.

## Gap queue (user harm order)
1. E — unique-scenario p99 1.39 vs sentry 0.87 ms (parity in repeat). Next probe: what
   `set_tag` + tag copy costs per capture, then wire-prepare bursts on worker threads.
2. B — `request` field 0% for both; wire request context for the http category.
5. Arena Phase 1 breadth: wire rollbar, bugsnag, honeybadger, elastic-apm, ddtrace, newrelic, otel
   adapters+decoders; framework apps (Django/Flask/FastAPI/Celery/asyncio/Lambda); F reliability; G setup cost.

## How
- One gap per cycle: probe -> fix -> rerun `python3 -m benchmarks.arena.run strelton sentry` ->
  keep only if numbers improve and nothing else drops -> gate -> commit.
