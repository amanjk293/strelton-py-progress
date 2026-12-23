# NEXT

Mission: `.agent/WORKER.md` (arena, Phase 2 loop). Scores: `/workspace/project/.agent/SCORES.md`.
All nine targets now run; newrelic is skipped with a stated reason (DECISIONS D35).

## Gap queue (user harm order)
1. ~~H — extra `type: request` event per HTTP request~~ DONE (e03824e7).
2. ~~Phase 2 — wire rollbar, bugsnag, honeybadger, elastic, ddtrace, otel into the report~~ DONE:
   all seven decoded, 97 unique events each. newrelic parked as skipped.
3. ~~Warning capture visibility~~ DONE: section A2 (coverage by category) shows strelton
   and sentry 6/6 on `warning` and every competitor 0/6 — they ship only `'UserWarning'`.
   Coverage no longer counts a type-only message as a capture.
4. **H breadth**: only strelton and sentry currently carry request context on the error
   event in the harness. Next question is whether strelton keeps that parity under
   FastAPI/Starlette and Django (the other two auto-instrumented frameworks it ships).
5. ~~Rollbar/bugsnag cause chains~~ DONE: it was our decoder, not them. Rollbar needs
   `body.trace_chain`, bugsnag needs `exceptions[0]`. Both now score 6/6 on `chained` and
   91/97 overall (warnings are their only miss). DECISIONS D37.
6. ~~F reliability~~ DONE: section F scores recover/500/429/garbage/closed. Strelton is
   the only target that both delivers after a transient failure and never exits non-zero
   (ddtrace also recovers; honeybadger exits 1).
7. ~~Strelton retry budget~~ PARTLY DONE (D39): unreachable now exits in ~1 s (was 12.7 s)
   and `close()` no longer double-spends the budget. Still open: a reachable collector
   returning 500/429 keeps strelton retrying for the caller's whole flush budget (10 s in
   the arena, 2.5 s at exit). Decide whether to cap it with a wall-clock retry window
   separate from the flush deadline.
8. **G setup cost**: time-to-first-event and install size per target are still unscored.
9. **Wire-size shape**: strelton's 36 KB vs elastic's 19 KB for the same 97 events. Check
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

9. **Strelton init is ~130 ms of module loading** (48 dataclasses, 42 redaction regexes). Cold
   `import strelton` is 15 ms because the facade loads in `init()`. Lazy imports only move the
   cost to first capture, so the real option is cheaper compilation (fewer/simpler patterns,
   `__slots__` classes). Section G shows bugsnag at 87 ms first event vs strelton 169 ms.
10. **deps footprint**: strelton 7 distributions / 2.1 MB against otel 29 / 9.4 MB and ddtrace
    29.5 MB own. Worth re-checking after any dependency change so the lead stays real.
