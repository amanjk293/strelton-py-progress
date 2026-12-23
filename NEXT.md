# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.

## Gap queue (user harm order)
1. ~~H — extra `type: request` event per HTTP request~~ DONE (e03824e7): opt-in flag,
   1 event per failure in section H.
2. Phase 2 — wire the remaining competitor adapters (rollbar, bugsnag, honeybadger,
   elastic, ddtrace, newrelic, otel) into the arena report.
5. Arena Phase 1 breadth: wire rollbar, bugsnag, honeybadger, elastic-apm, ddtrace, newrelic, otel
   adapters+decoders; framework apps (Django/Flask/FastAPI/Celery/asyncio/Lambda); F reliability; G setup cost.

## How
- One gap per cycle: probe -> fix -> rerun `python3 -m benchmarks.arena.run strelton sentry` ->
  keep only if numbers improve and nothing else drops -> gate -> commit.
