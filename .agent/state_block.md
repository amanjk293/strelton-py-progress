
## state of this table

Twelve full nine-target runs on `redaction/platform-tokens` (`efe38f48`, one delivery worker by
default) at 2026-12-24 13:59, 14:14, 14:35, 15:59, 16:19, 16:50, 17:08, 17:30, 17:50 and 2026-12-25
05:44, 06:05, 06:38 agree on D, A and G (D 0.84-0.89 MB, peak 0.75-0.78, gc 7/3; A 27.0-27.2x at
21255-21370 bytes; G 5-8 / 136-141 / 154-159 ms) and E to 0.011 ms, so these rows are reproducible
rather than lucky samples. The 06:38 G spike (8 / 141 / 159) ran beside a concurrent test suite, which
is why the band is wider than the 5-6 / 136-138 / 154-157 it had held for nine runs. The 17:50 unique p99 of 0.244 did not repeat (05:44: p50 0.122, spread
0.121-0.124), so it was noise.

Where strelton stands, per section:
- D memory: **43% of the gap closed this cycle, column still lost**. rss delta 0.85 MB against
  sentry 0.62, elastic 0.53, honeybadger 0.04, rollbar/ddtrace/otel 0.00 (bugsnag 44.21). It was
  4.28 MB this morning: idle workers pinned the batch they had just sent (235 events, D68), which
  took it to 2.57, and shipping one worker instead of four took it to 0.85 (D69), because section D
  measures `workers x batch_size` events in flight. Peak 0.77 MB is the best of the SDKs that
  deliver an event at all (sentry 0.92, elastic 0.67); gc collections are 7 against sentry's 3.
  What is left is bounded and tracks the batch: batch 16 measures 0.46 MB, but each halving doubles
  the POST count and A's ratio falls with it (64 -> 27.1x, 32 -> 25.3x, 24 -> 23.7x, 16 -> 20.1x,
  elastic sits at 19.2x), so the defaults keep the ratio.
- E performance: **first in both scenarios, best numbers in the field**. repeat 0.187-0.197 ms /
  4453-5044 ev/s, unique 0.121-0.128 ms / 7148-7749 ev/s; the next best are otel 0.407-0.409 and
  ddtrace 0.406-0.414, sentry 1.16-1.17 / 0.54-0.56. p99 leads too (0.393-0.423, 0.217-0.244; the one
  0.244 did not repeat on 2026-12-25).
- A capture: 97/97 at 21315-21370 bytes / 27.0-27.1x, best ratio in the field (elastic 19.2x at 91/97,
  sentry 3.6x at 172 kB, the rest 1.0x). The ratio is a POST-count effect: 3 POSTs for 97 events,
  and the redaction passes of D75-D77 did not move it.
- A2 coverage: 13/13 categories complete; only sentry matches. The other six miss `warning`.
- B debug value: complete on every field except `request`, where the field is not delivered at all
  (see the notes).
- C privacy: no secrets leaked, 10 events carry a `[Filtered]` mask, 6/6 safe text kept; sentry
  leaks all 12 planted secret kinds, the other six leak most of them.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.32-0.33 s
  vs 3 attempts, 0 delivered) and survives all five collector failure modes with exit 0. One
  worker cost nothing here: 0.29-0.33 s, against 0.36 with four.
- G setup: import 5 ms and 154-156 ms to process exit, both fastest of the nine; 1.3 MB sdk / 2.1 MB
  deps / 7 dists. First event 136-138 ms is bound by what one delivery needs: ~20 ms interpreter, 5 ms
  import, ~90 ms of our modules (redaction 21, breadcrumbs 26, config 11, `dataclasses` 34 over 33
  classes, `re` 39 over 127 compiles) and ~24-31 ms of `http.client` + `ssl` + `urllib.request` for
  the POST itself. D71 took `http.client` and `ssl` off the *startup* path (no change here, the
  worker still needs them before it can send) and D65 parks the rest; bugsnag's 83 ms is out of
  reach without dropping the capture-side work that keeps E at 0.19 ms.
- H: four of eight produce an event with their own flask integration enabled; strelton and sentry
  carry all four fields, rollbar drops query, otel drops headers, elastic no context,
  bugsnag/honeybadger/ddtrace nothing.
- H2: all fifteen auto-instrumented framework paths give one ValueError with full request context, a
  route template, and no leaked token (fourteen frameworks; django is driven twice, WSGI and ASGI,
  because `get_asgi_application()` is wrapped separately, D82). Tornado and cherrypy have no rule table, so both templates
  are reconstructed: tornado's positional groups are named `{arg}`, `{arg2}` (`/orders/{arg}` instead
  of `([^/]+)`, D70), and cherrypy's segments are named after the handler parameters the dispatcher
  passed them to (`/orders/48213` -> `/orders/{order_id}`, D72).

Editorial block: kept in `.agent/state_block.md` and re-spliced after a full run (a run rewrites
this file from `.agent/SCORES.json.gz`); `--render-only` re-renders the tables without measuring
and preserves it.
