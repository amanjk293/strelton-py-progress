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
4. ~~H breadth~~ DONE (D41): section H2 drives flask, starlette, fastapi and django.
   It found three real defects — ASGI capture had no url/query_string, django only
   captured when the app was built through `get_wsgi_application()`, and the django
   factory emitted the duplicate request event (missing `auto=True`). All fixed; H2
   now shows one `ValueError` per framework with url/method/headers/query, exit 0.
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
8. ~~G setup cost~~ DONE (D40): section G scores cold import, spawn→first event, spawn→exit,
   own MB, deps MB and dist count. Strelton first on import and footprint, second on process.
9. **Wire-size shape**: strelton's 36 KB vs elastic's 19 KB for the same 97 events. Check
   whether the extra 15 KB is source-line pre/post context that users actually want, and
   whether compression level is the better trade than dropping data.

10. ~~bottle/cherrypy/falcon/pyramid parity~~ DONE (D42): installed all four, H2 covers eight
    frameworks, and the probe found a bigger defect than expected — `exception.values` was
    ordered main-first, the reverse of Sentry's contract, so every Sentry-compatible consumer
    showed the *cause* as the primary error. Fixed, plus cherrypy's mount-relative path/url.
11. ~~aiohttp/tornado parity~~ DONE (D43): real-socket probes; both reported no url (yarl.URL,
    and tornado's host/path-only request), and aiohttp shipped an ungated `type: request`
    event because `frameworks._finish` ignored `_should_emit` — the same defect D41 fixed for
    django was still live on aiohttp, sanic, blacksheep, robyn and reflex.
12. ~~quart/litestar parity~~ DONE (D44): H2 is twelve frameworks wide. quart was already
    clean; litestar's `after_exception` hook passed method/path only, so it now builds the
    whole request from the ASGI scope. Grouping gap found at the same time: fastapi,
    starlette, litestar and tornado named transactions with the raw path — all fixed.
13. ~~sanic parity~~ DONE (D45): first framework to pass its first probe — the D43 gate fix
    had already removed its duplicate request event. H2 is thirteen wide.
14. ~~blacksheep parity~~ DONE (D46): unredacted query mapping (a client-secret leak),
    byte-pair headers and raw-path transactions, all fixed. H2 is fourteen wide.
15. ~~privacy table could not fail~~ DONE (D47): H2 `secret` column + leak_control.py
    negative control; section C scans request/contexts. The scan is a literal grep, so
    base64/hashed leaks would still pass — a deliberate limit, recorded in D47.
16. ~~celery trace continuity~~ DONE (D48): apply_async/send_task now inject traceparent/b3/
    baggage, late-registered tasks are covered via task_prerun/postrun signals, and an owner
    map stops double reporting. Tests use celery's memory broker, no mocks.
17. ~~sqlalchemy spans~~ DONE (D49): dialect naming (no more "SELECT None"), failed queries
    now emit error spans, timing moved off the shared dict onto the execution context.
18. **NEW: still unprobed** hug, robyn, reflex (registered installers in
    `integrations/frameworks_auto.py` that nothing exercises), and the non-web side: celery,
    sqlalchemy, mcp, data_apps, verify, otel_bridge. hug is unmaintained and may not install
    on 3.13; robyn pulls a rust toolchain. reflex needs next/npm, so the non-web side
    (celery beats as spans, sqlalchemy query spans) is the cheaper next target.
19. cherrypy's route is still the concrete path: `default(self, order_id)` dispatch has no
    template to report. If cherrypy grouping matters, that needs a dispatch-rule scrape.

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

10. **Strelton init is ~130 ms of module loading** (48 dataclasses, 42 redaction regexes). Cold
   `import strelton` is 15 ms because the facade loads in `init()`. Lazy imports only move the
   cost to first capture, so the real option is cheaper compilation (fewer/simpler patterns,
   `__slots__` classes). Section G shows bugsnag at 87 ms first event vs strelton 169 ms.
20. **deps footprint**: strelton 7 distributions / 2.1 MB against otel 29 / 9.4 MB and ddtrace
    29.5 MB own. Worth re-checking after any dependency change so the lead stays real.
