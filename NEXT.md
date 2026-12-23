# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.
All nine targets now run; newrelic is skipped with a stated reason (DECISIONS D35).

## Gap queue (user harm order)
1. ~~H — extra `type: request` event per HTTP request~~ DONE (e03824e7).
2. ~~Phase 2 — wire rollbar, bugsnag, honeybadger, elastic, ddtrace, otel into the report~~ DONE:
   all seven decoded, 97 unique events each. newrelic parked as skipped.
3. **Warning capture**: competitors lose the warning text (`'UserWarning'` instead of the
   message) and strelton is at parity with sentry here. No strelton gap, but section A's
   sub-97 counts for rollbar/bugsnag/elastic come mostly from this — worth an explicit
   `warning` category row so the loss is visible per SDK instead of buried in A.
4. **H breadth**: only strelton and sentry currently carry request context on the error
   event in the harness. Next question is whether strelton keeps that parity under
   FastAPI/Starlette and Django (the other two auto-instrumented frameworks it ships).
5. **F reliability / G setup cost**: no scored section yet for collector-down, rate limits,
   500s or time-to-first-event. The collector already supports those modes; only the
   scoring is missing.
6. **Wire-size shape**: strelton's 34 KB vs elastic's 19 KB for the same 97 events. Check
   whether the extra 15 KB is source-line pre/post context that users actually want, and
   whether compression level is the better trade than dropping data.

## Parked / needs a decision
- newrelic: to score it fairly someone must emulate the New Relic connect handshake
  (`/agent_listener/invoke_raw_method?method=connect` with a valid `agent_run_id`) *and*
  the API redirect it performs first, or run a real NR account. Not the arena's job today.
- ddtrace/flask: `ddtrace.patch(flask=True)` yields no error payload for the H scenario in
  this harness. If H is to be a real comparison for ddtrace, its flask integration needs
  to be verified against a minimal app outside the arena first.

## How
- One gap per cycle: probe -> fix -> rerun `python3 -m benchmarks.arena.run <all sdks>` ->
  keep only if numbers improve and nothing else drops -> gate -> commit
  STATE.md/NEXT.md/DECISIONS.md.
