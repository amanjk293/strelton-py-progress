# SCORES.md

Measured by `scorecard/run_scorecard.py` against **sentry-sdk 3.1.0** on the same
planted failures (Python 3.13). No network: sentry events are intercepted via
`before_send` + no-op transport. Raw data: `scorecard/last_run.json`.

Reproduce: `python scorecard/run_scorecard.py`

## Per-scenario

| scenario | metric | strelton | sentry-sdk |
|---|---|---|---|
| script (manual capture) | captured | yes | yes |
| script | function names correct, none `[Filtered]` | yes | yes |
| script | in-app source-line coverage | 1.0 | 1.0 |
| script | `mechanism.handled` correct | yes | yes |
| script | **secret leaks in sent message** | **0** | 1 |
| flask (unhandled 500) | captured / handled=False correct | yes | yes |
| flask | request captured, duplicate header keys | yes / 0 | yes / 0 |
| flask | **secret leaks** | **0** | 1 |
| fastapi (unhandled 500) | captured / handled=False correct | yes | yes |
| fastapi | request captured, duplicate header keys | yes / 0 | yes / 0 |
| fastapi | **secret leaks** | **0** | 2 |

## Cost

| metric | strelton | sentry-sdk |
|---|---|---|
| capture overhead (us/event, no transport) | ~309 | ~531 |
| peak memory for 200 captures (KB, tracemalloc) | ~10 | ~61 |
| grouping: distinct groups for same bug across 10 varying ids | 1 | n/a (server-side) |

## Honest notes

- The historic sentry-sdk bugs from WORKER.md **did not reproduce** in 3.1.0 under
  this harness: function names were real (not `[Filtered]`), Flask/FastAPI escaped
  errors were `handled=False`, and we saw no duplicated request keys. We are not
  making a check easier by claiming otherwise; those are ties today.
- Strelton's clear wins measured here: **client-side secret scrubbing** (messages,
  user, headers, tags, extra, exception text, and literal tokens in source
  context), **lower overhead**, **lower memory**, and **deterministic local
  grouping**.
- Source-context literals of an unknown format (e.g. a made-up `tok_live_...`
  hardcoded next to the raise) are only scrubbed when they match a known token
  pattern. Runtime data in those fields IS scrubbed. Treat this as a known limit.

## Next targets (do not make a check easier)

1. Async unhandled paths (asyncio task exceptions, threads) for both SDKs.
2. A real WSGI/ASGI server subprocess to measure true end-to-end overhead.
3. Breadcrumbs, spans, logs/metrics parity.
