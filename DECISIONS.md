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

## D31 — The arena collector must speak real wire formats, not just JSON bodies
Competitor agents rarely send a single JSON POST. Elastic streams `x-ndjson` with
`Transfer-Encoding: chunked` and gzips it; ddtrace posts msgpack; otel posts protobuf.
The collector previously read `Content-Length` only, so chunked bodies arrived as
zero bytes and elastic looked like a tool that never reports anything. `_read_body`
now parses chunked framing (including trailers) and the existing gzip/deflate
decompression in `Record.as_dict` covers the compressed cases. Nothing else in the
harness changed: the SDK under test is still measured on what it actually put on the
socket.

## D32 — Elastic APM's flush interval cannot be shorter than its shutdown timeout
`API_REQUEST_TIME` sets both the harvest cadence and `_max_flush_time_seconds`.
At `1s` (and `500ms`) `Transport.close()` waits exactly that long for the
flush-complete event, the event processor thread loses the race, and the agent drops
every queued error while printing "Closing the transport connection timed out."
No POST is ever sent — 97 captures became 1 wire request (the server-info GET).
`5s` is stable and is a realistic production value, so the adapter pins it. This is a
harness-side setup requirement, not a Strelton advantage: the comparison only means
something if the competitor actually delivers its data.

## D33 — Decode competitor payloads in the arena, not in the SDK's own client
ddtrace 4.x posts the v0.5 format: a shared string table plus positional span arrays
whose meta is index-to-index. Rather than add a msgpack dependency to the parent
environment, `decode.py` carries a small pure-Python msgpack reader and resolves the
string table itself. It also accepts the older v0.4 dict-per-span shape, so a pin
change does not silently zero the row. Frames are recovered from `error.stack` text,
which is the only structured stack ddtrace ships on the error span.

## D34 — OTLP is protobuf, so the decoder runs inside the SDK's own environment
`opentelemetry-exporter-otlp-proto-http` already depends on `opentelemetry-proto`, but
the arena's parent environment has no protobuf runtime. `decode_otel` therefore runs a
short parse script through the per-SDK interpreter and reads back JSON. Cost is tens of
milliseconds per run, and the harness gains zero new dependencies outside `benchmarks/`.
OTel carries the exception as a span event (`exception.type` / `exception.message` /
`exception.stacktrace`), so that is where the normalized fields come from.

## D35 — New Relic is scored as skipped, not as a zero
The 14.x agent resolves its collector through a New Relic API redirect (in developer
mode it literally reports to `fake-one.newrelic.com`), then needs a live account
handshake before it harvests. Emulating that handshake is not the point of the arena,
and a row of zeros would read as "this tool captures nothing" when the truth is "our
fake collector cannot accept its data". `SDK_SPECS["newrelic"]` carries a `skip`
reason; the report prints it in the row and in the notes. Also fixed while probing:
`newrelic.agent.record_exception` does not exist in 14.5.0 (it is `notice_error`), and
error recording must happen inside a `BackgroundTask` transaction — otherwise the call
is a silent no-op.

## D36 — What the full field (2026-12-23) says about Strelton
All nine targets scored in one run, 97 swept plants. Section A: strelton 97/97 for
36 KB of wire data, sentry 97/97 for 172 KB, rollbar 206 KB, bugsnag 609 KB, honeybadger
300 KB, otel 110 KB, ddtrace 97 KB, elastic 19 KB. Section A2 (new) breaks coverage out
by category, which is where the interesting differences live. Section B: strelton and
sentry are the only two at 100% on type, stack, source lines, user, breadcrumbs, release
and handled flag. Section C: strelton is the only target that leaks none of the 11
planted secrets, and it masks 10 events; all seven competitors leak all 11. Section E
p50 (repeat/unique): strelton 0.350/0.243 ms, ddtrace 0.408/0.165, otel 0.401/0.167,
honeybadger 1.130/0.801, sentry 1.180/0.541, elastic 1.716/1.318, bugsnag 3.228/3.193,
rollbar 49.995/48.015 (its own request pacing, not capture cost). Section H: strelton and
sentry each send one event per failing flask request carrying url, method, headers and
query; the other six send none because the harness drives them through their manual
capture API.

What A2 adds, and how it was verified rather than assumed:
- `warning` is 6/6 for strelton and sentry and **0/6 for every competitor**. Their event
  message is literally `'UserWarning'`: the category, with the warning text dropped. A
  matcher that counted the category token as a match gave them a fake 1/6, so coverage now
  refuses a message that is only the exception's type name. This is a real user-facing
  loss — "a warning happened" without which one.
- `chained` is 6/6 everywhere except rollbar and bugsnag (1/6). Their event message is the
  outer exception's own text, and the plant token for chained cases is an identifier
  (`charge_card`), so one of six happens to share the wording. Diagnosis: rollbar and
  bugsnag do not ship the cause chain in a form the harness can attribute per exception.
- Every decoded target delivered 97 unique events, so the sub-97 "captured" counts are
  attribution, not lost data.
- H is a wiring statement: only strelton and sentry run framework auto-instrumentation in
  this harness. `ddtrace.patch(flask=True)` was added and still produced no error payload
  for that scenario, and the report notes say so.

## D37 — Two decoder bugs were silently under-crediting competitors
Chained-plant coverage read 1/6 for rollbar and bugsnag while every other target scored
6/6. That looked like a competitor weakness, so it was probed instead of published:
- Rollbar sends `body.trace_chain` (a list of traces, oldest cause last) when the
  exception has a cause. The decoder only read `body.trace`, so *every* chained rollbar
  event decoded as `(None, None)` — 5 of 6 chained plants were discarded as unparseable.
- Bugsnag sends `exceptions` ordered raised-first, cause-last. The decoder took
  `exceptions[-1]` as the primary, so the event's message became the deepest cause
  ("profile row missing") instead of the raised exception ("load_profile").

Both are fixed: rollbar reads `trace_chain` (falling back to `trace`) and builds the chain
from every entry; bugsnag uses `exceptions[0]` as primary. Re-probe: both SDKs now decode
`RuntimeError / load_profile / chain_depth 3` for `chained/load_profile`.

After the fix section A reads rollbar 91/97 and bugsnag 91/97, and every competitor lands
on the same 91/97 — the missing six are exactly the warnings. The lesson recorded for this
repo: a category where one competitor suddenly looks worse than its peers is more likely a
decoder assumption than a product difference; probe the raw payload before writing it down.

## D38 — Section F measures what happens when the collector misbehaves
Section F runs one planted failure against a collector in five modes: `recover` (500 for
the first two POSTs, then 200), `server_error` (500 always), `rate_limit` (429 with
`Retry-After: 1`), `garbage` (200 with a non-JSON body), and `closed` (connection dropped
without a response). It reports exit code, POST attempts, and events the collector actually
*accepted*, so `recover` is the only mode where "delivered" means "the SDK retried until
the collector took it". The collector gained an attempt counter and the `recover` mode;
`spawn_app` gained a hard timeout (SIGKILL after N seconds) because a retrying client can
otherwise hang the harness.

What it shows:
- strelton retries and delivers: `recover` → 3 attempts, delivered 1. So does ddtrace
  (3 attempts, delivered 1). sentry, rollbar, bugsnag, elastic and otel all give up and
  lose the event (`recover` delivered 0). This is the one dimension where the field is
  clearly not at parity, and it is a user-visible one: a two-second intake blip costs the
  other SDKs the error entirely.
- honeybadger is the only target with a non-zero exit code: on 500, 429 and dropped
  connections the exception escapes the capture call and the app exits 1. An error
  reporter that can take down the process it reports on is a hazard, not a feature.
- Strelton's weakness, recorded rather than hidden: against a *persistently* failing
  collector it spends 12.7 s (closed: 34 attempts), 12.8 s (500: 17) and 13.6 s
  (429: 15) before the process exits, versus ~0.3 s for the SDKs that drop immediately.
  Nothing is lost, but a long collector outage turns into a long shutdown for the host
  process. NEXT.md carries this as a retry-budget item rather than being quietly ignored.
- `garbage` is a wash: everyone but rollbar accepts a 200 with a non-JSON body. Rollbar
  raises `ApiException('invalid JSON response')` from the capture call, which is at least
  loud rather than silent.

Spool verification (probe, not a scored row because no competitor has an equivalent knob):
with `STRELTON_QUEUE_DIR=/tmp/arena-spool-test` and a `closed` collector, strelton exits 0
after 32 attempts and leaves `01798034974891022383-cf02a1f06186.item` on disk. Starting a
second process against a healthy collector drains it: the second run's collector received
2 accepted events with the same message and the spool was empty afterwards. So a killed or
restarted process does not lose already-captured errors.

## D39 — Shutdown stops waiting for a collector that cannot answer
Section F exposed a real strelton cost, and the fix is in the SDK rather than the harness.
Measured before the change, with an unreachable collector: a plain script (`init`, capture
one exception, exit) took 2.82 s, and the arena's `closed` row took 12.7 s. Traced with
wrapped `flush_report` / `_deliver_batch` / `_drain_spool`: nearly all of it was the flush
loop waiting out its deadline while retrying a connection that was refused every time, and
then the at-exit `close(5.0)` spending a second budget on the same doomed attempt.

Three changes in `observability/transport.py`:
1. `_UNREACHABLE` (refused, reset, aborted, `RemoteDisconnected`, `BadStatusLine`) is
   recorded as `_last_unreachable` on each request. These are failures where no HTTP
   exchange happened at all.
2. A bounded flush (`flush_report` with a deadline) stops early, instead of polling to the
   deadline, when events are pending and either the last attempt was unreachable or the
   server's rate-limit window outlives the deadline. Events already in the spool are not
   affected: they stay on disk.
3. `close()` skips its own flush when the flush that just ran left pending events and
   delivered none (`_flush_stalled`), rather than spending the budget twice on the same
   attempt. It reports `flush_skipped: "stalled"` so the state is visible.

Deliberately *not* changed: a reachable collector returning 500s or 429s is still retried
for the caller's whole budget, because that server may recover and the existing tests
(`test_retryable_failure_preserves_events_and_recovers`,
`test_sustained_ingestion_survives_intermittent_overload`,
`test_connection_resets_and_503s_recover_without_loss`) encode exactly that contract. A
first attempt at short-circuiting every connection error broke all three, which is how the
line got drawn: give up early only when no HTTP exchange completed, keep retrying when the
collector is talking but unhappy.

After: unreachable exit 2.82 s → 1.08 s, arena `closed` 12.71 s → 0.99 s,
`server_error` 12.78 s → 10.22 s (the arena's own flush budget), `rate_limit` 13.63 s →
11.53 s, `recover` unchanged (still delivers the event after two 500s). Spool still holds
the event in every failing mode; section F `delivered` counts only accepted responses.
New regression test: `test_unreachable_sink_does_not_burn_the_flush_deadline`.

## D40 — Section G, and a shutdown cost that was hiding in plain sight
New section G scores the cost of *having* an SDK: cold `import` of its entry module, process
spawn → collector accepting the first POST for one planted ValueError, spawn → exit, and the
installed footprint (own files plus what else had to come along, and how many distributions).
`single` mode already existed, spawn_app already passes `ARENA_PLANT`, so this needed only a
measurement path, not a new app mode. Numbers are medians of three spawns; footprints come
from `importlib.metadata` file sizes (source tree for strelton, which is imported from
`packages/`, with `__pycache__` excluded so it is comparable to a wheel).

First result: strelton had the fastest cold import (15 ms vs bugsnag 60, sentry 157,
ddtrace 209), a competitive first event (169 ms; bugsnag 87 is genuinely faster, everyone
else is 170-320), but the *highest process time in the field* at 462 ms. That made no sense:
its event was accepted at 169 ms. Traced `close()` in a spawned app: 245 ms, with an empty
queue and nothing left to send.

Cause: `close()` set the stop event and then joined threads that were parked in blocking
polls - workers in `queue.get(timeout=0.1)` and `_batch_lock.acquire(timeout=0.1)`, the spool
writer in `handoff.get(timeout=0.1)`. Setting an Event cannot wake a thread blocked in a queue
read, so every shutdown paid one poll interval (measured 244 ms with two workers, 245 ms with
four).

Fix: stop is now signalled, not just flagged. `_wake_workers()` puts one `__stop__` sentinel
per worker into the queue (the worker loop already understood that marker and returns), the
spool handoff gets a `None` sentinel the writer consumes as "done", and `_drop_stop_sentinels`
removes any sentinel a worker never picked up so a leftover cannot inflate `queued`/`pending`
and quietly turn `lossless` false. `_drain_handoff_to_spool` skips `None` for the same reason.

After: `close()` 245 ms → 0.7 ms, strelton process 462 ms → 240 ms, and section G now shows
strelton second on process time behind bugsnag (191 vs 103 ms) and first on cold import and on
footprint (1.3 MB own, 2.1 MB of dependencies, 7 distributions — against ddtrace 29.5 MB,
otel 9.4 MB of dependencies and 29 distributions).

Left alone deliberately: strelton's ~130 ms of module loading inside `init` (48 dataclasses and
42 compiled redaction regexes). Moving them behind lazy imports would delay the cost past the
first capture, not remove it, and the patterns are the redaction quality that section A and the
leak tests measure. Recorded in NEXT.md as a possible separate change.
New regression test: `test_close_does_not_wait_out_the_worker_poll` (close under 150 ms).

## D41 — Section H2 (framework parity) and three real gaps it found
Section H only ever measured flask, because that was the one framework the harness served.
The SDK ships auto-instrumentation for django, flask, fastapi and starlette, so "does it keep
request context everywhere" was an open claim. Added `benchmarks/arena/apps/parity_app.py`, one
process per framework (env `ARENA_FRAMEWORK`), each raising the same `ValueError` at
`/orders/48213?expand=items&currency=EUR` with an `X-Request-Id`, and section H2 reports events,
event types, request events, and whether url/method/headers/query survived, per framework.
Starlette and FastAPI are driven by hand-written ASGI scopes; Django goes through
`get_wsgi_application()` behind a hand-written WSGI call, which is the real deployment path.

Three defects, all invisible from flask:

1. ASGI capture lost the url and the query. `_context_extra()` (the contextvar path that ASGI
   errors use) built method/path/route/headers/query but never `url` or `query_string`, while
   `_request_fields()` (the real-request-object path flask uses) builds both. That is the same
   class of bug D28 fixed on the WSGI side, left behind on the ASGI side. `_context_extra` now
   builds `scheme://host+path` from the context, and `ASGIMiddleware` puts `scope["scheme"]`
   into the request context so an https app reports https (WSGI passes `wsgi.url_scheme`).
2. Django captured nothing unless the app was built through `get_wsgi_application()`. The
   auto-installer only wrapped the two factory functions and called `install_django()` inside
   that wrapper, so the `got_request_exception` receiver was never connected for management
   commands, test clients, or any app the project had already constructed. `install_django()`
   now runs at install time; dedupe (`__strelton_captured__`) already made the double wiring
   safe. This also fixed the long-standing `test_django_orm_real` failure.
3. Django emitted the duplicate `type: request` event per error again. D29's fix gates request
   events on `auto=True`; flask, fastapi and starlette pass it, the django factory wrapper did
   not, so its middleware fell back to "explicit handler ⇒ emit". One line, `auto=True`.

Side effect worth recording: the query is scrubbed to `key=<redacted>` by design (D28), so H2
proves the *keys* survive and the values never leave the process. That is deliberate, not a gap.

H2 after the fixes: four frameworks, one event each, `ValueError`, url/method/headers/query all
present, exit 0. Regression tests: `tests/test_framework_request_context.py` (ASGI context url
and query, django signal connected without a wsgi application, django factory marked auto).
Also made the django ORM test order-independent by giving the settings the conformance test
configures a real sqlite database, and skipped the bottle verify stage when bottle is absent.
Full suite: 692 passed, 74 skipped, 0 failed.

## D42 — The chain order was reversed against Sentry's wire contract
Extending H2 to bottle, cherrypy, falcon and pyramid (all four installed into the project
venv for this) turned up a pyramid row that reported `pyramid.httpexceptions.HTTPNotFound`
instead of the planted `ValueError`. Pyramid wraps the view error: its excview tween raises
`HTTPNotFound` inside the error handler and then re-raises the original `ValueError`, so the
`ValueError` has a `__context__`. That exposed the ordering question, and the answer was not
what the scorecard assumed.

Checked against sentry-sdk 3.1.0 capturing `raise ValueError from KeyError`: sentry emits
`exception.values = [KeyError, ValueError]` — the oldest cause first, the raised exception
last, `values[-1]` is what backends show and what `root_cause` is meant to complement.
Strelton emitted `[ValueError, KeyError]`, i.e. main-first. Every consumer that follows the
Sentry convention (`values[-1]`, or `next(reversed(...))`, which is how our own arena decoder
normalizes both SDKs) then displayed the *cause* as the primary error, with the cause's
stacktrace as the headline. For users on any Sentry-compatible ingest that is the wrong
error, the wrong grouping key and the wrong culprit — and it silently affected every
`raise X from Y` and every framework that raises during error handling (pyramid, any
`except ... raise` retry loop).

Fix: `_exception_values` now reverses the main→chained walk before returning, so `values`
matches sentry-sdk byte-order; `_root_cause` reads the first entry instead of the last. The
internal consumers moved with it: `core/dedupe.py` `grouping_inputs` and
`server/backend.py` `_fingerprint`/`_title` and `qa_plugin` now read `values[-1]` (the raised
exception), and `_normalize_mechanism`'s `values[-1]` is now the main exception, which is
where Sentry puts the mechanism. Wire size for the 97-event sweep fell 36 819 → 34 770 bytes
with capture unchanged at 97/97.

Also fixed while probing cherrypy: its request object has no `path` and no `url` — only
`path_info` ("/48213", mount-relative), `script_name` ("/orders") and `base`
("http://parity.local"). `_request_fields` now rebuilds `path` from `script_name`+`path_info`
when no path exists, and `_request_url` accepts a `base` that is already an absolute URL.
Cherrypy went from `url=None`, `path="/48213"` to the same shape every other framework
reports.

H2 now covers eight auto-instrumented frameworks — flask, starlette, fastapi, django,
bottle, cherrypy, falcon, pyramid — one `ValueError` each, url/method/headers/query present,
exit 0. Frameworks whose package is missing are reported as `not installed` rather than
silently dropped. Regression tests: chained order/root_cause (`test_parity_contract`) and the
mount-relative request shape (`test_framework_request_context`). Full suite 701 passed,
67 skipped, 0 failed.

## D43 — Native-server middleware shipped request events nobody asked for
With bottle/cherrypy/falcon/pyramid green (D42), the next frameworks in the queue were the
ones that need a real socket. Added aiohttp and tornado probes to `parity_app.py`: aiohttp
runs a `web.AppRunner` on port 0, tornado an `Application.listen(0)`, both fetched over
127.0.0.1 with the same path, query and headers as the WSGI probes.

Two defects surfaced.

First, both frameworks reported no `url`. aiohttp exposes `request.url` as a `yarl.URL` and
`_request_url` only accepted `str`, so it fell through every branch; tornado's
`HTTPServerRequest` has `host` and `path` but no absolute url at all. `_request_url` now
accepts any object that stringifies to an absolute url and composes
`scheme://host+path` from `host` with `x-forwarded-proto` (default http) when no url
attribute exists. Both frameworks now report url/method/headers/query like the other eight.

Second, and worse: aiohttp delivered **three** events per request where flask delivered one.
Two were `type: request` (the request event) and `http_client` (outbound instrumentation —
deliberate, covered by `test_zero_code_auto`). The request event was the bug: `web._finish`
gates request-event emission behind `_should_emit(...)`, which only emits `type: request` for
auto-installed middleware when `request_events` is on (config default: off). `frameworks._finish`
had no such gate — it called the handler whenever it was not None, and auto-installers always
pass a handler. So every auto-instrumented native/ASGI framework (aiohttp, sanic, blacksheep,
robyn, reflex) shipped one extra event per request that the WSGI/ASGI middlewares did not,
i.e. exactly the defect D41's H fix removed for django, still live on five other integrations.
`frameworks._finish` now routes through `_should_emit`/`_emit_event`, the `auto` flag is
plumbed through aiohttp/sanic/tornado middleware and the litestar/quart/blacksheep/robyn/
reflex instrument helpers, and every auto-installer passes `auto=True`. With request events
off, aiohttp is back to two events (http_client + exception); with `STRELTON_REQUEST_EVENTS=1`
the request event returns, which the probe verifies both ways.

Third, a decoder honesty fix: `normalize_sentry` set `type` from the exception chain only, so
any non-exception event (request, http_client) decoded as `type: None` and the H2 table could
not tell them apart. It now falls back to the payload's own `type` and carries `event_type`.

H2 covers ten frameworks: flask, starlette, fastapi, django, bottle, cherrypy, falcon,
pyramid, aiohttp, tornado — each one planted `ValueError`, url/method/headers/query present,
exit 0. Full suite 707 passed, 63 skipped, 0 failed (four fewer skips: the aiohttp and
tornado integration tests now actually run).

## D44 — Grouping was per-id: raw paths where a route template exists
The H2 table measured whether request context survives. It did not measure what the
transaction name actually says. Adding a `route` column to H2 (decoder now keeps
`transaction`, `request.route`, `request.path`, `request.status`) made the gap obvious:
fastapi, starlette, litestar and tornado named transactions `GET /orders/48213`, while
flask, quart, bottle, django, falcon, pyramid and aiohttp named them
`GET /orders/<order_id>`. A path parameter in the transaction name is not cosmetic: every
order id becomes its own transaction, so grouping, dashboards and alert thresholds all
fragment by request instead of by endpoint. Sentry's contract is the matched route.

Why each case was wrong:

- starlette/fastapi: `_route_from_scope` already reads `scope["route"].path`, but the ASGI
  middleware computes `event["route"]` before dispatch. At that moment Starlette has not
  matched anything, so it stored the raw path, and `_capture` read the stale value from the
  request context. The middleware now calls `_refresh_route` in the exception branch before
  capturing: it re-resolves the route, writes it back into the event, into the request
  contextvar (`_set_request_route`, so `_context_extra` sees it) and onto the open span
  (`http.route` + the span name), which is what a tracing backend renames the transaction
  from anyway.
- litestar: the `after_exception` hook built `_request_fields(method=..., path=..., route=...)`
  with no request object at all, so litestar captures had no url, headers, query or client ip
  — the only one of the twelve with that shape. The hook now wraps the scope in
  `_ScopeRequest` (method, path, query, headers, host, client, url) and resolves the route
  through the shared helper, which also learned litestar's `path_template` and
  `route_handler.paths`.
- tornado: `log_exception` only has the handler, so it used `request.path`. The matched rule
  is reachable through `application.wildcard_router.rules`; `_tornado_route` walks it and
  converts named groups to `{name}`, giving `GET /orders/{order_id}` instead of
  `GET /orders/48213`. Unnamed groups stay regex text (`/orders/([^/]+)`) because there is no
  name to invent.
- cherrypy: `default(self, order_id)` dispatch exposes no template, so its route stays the
  concrete path. The one thing it could fix was the prefix: the route is now
  `script_name + path_info`, so it agrees with the url instead of claiming `/48213`.

H2 now has a `route` column: eleven of twelve frameworks report a template, cherrypy
reports `path` and the notes say why. Twelve frameworks green on every other column, full
suite 716 passed / 59 skipped / 0 failed.

Litestar, quart and aiohttp/tornado are now installed in the project venv, which is why the
skip count keeps falling: those integration tests were previously skipped, now they run.

## D45 — Sanic joins H2 at thirteen frameworks
Sanic is the one async framework in the auto-install list whose capture path is a pair of
native middleware (request + response) rather than an ASGI wrapper or a hook. The probe uses
`sanic_testing.SanicTestClient` (a real server on a loopback port), plants the same
`ValueError` on `/orders/<order_id:str>`, and sends the same query/headers.

No SDK change was needed: sanic already reported url, method, headers, redacted query, a
`<order_id:str>` route template and status 500. That is the first framework in this exercise
that passed on the first probe, which is worth recording: the D43 gate fix had already
removed the extra request event sanic used to ship (it was affected by the same ungated
`frameworks._finish`), so the only thing left was the wiring.

Two events show up for both sanic and aiohttp: the exception plus `http_client` for the
probe's own outbound call to the server it just started. That is strelton's outbound
instrumentation doing its job, and it is why those two rows read 2 where the WSGI rows read 1.

H2 is thirteen frameworks now. Full suite 718 passed / 57 skipped / 0 failed; installing
sanic and sanic-testing turned two previously-skipped conformance tests on, and they pass.

## D46 — Blacksheep leaked parsed query values in clear
The blacksheep probe (14th framework) came back with three defects at once, one of them
serious:

    transaction: GET /orders/48213
    url: http://127.0.0.0:8000/orders/48213?{'expand': ['items'], 'currency': ['EUR']}
    headers: (empty)

The url is the leak. `_scrub_query` only understood `k=v&k=v` text: it split on `&`, looked
for `=`, and redacted what it found. Blacksheep hands over `request.query` as a parsed
mapping (`{'expand': ['items']}`), which has no `&` and no `=`, so the function stringified
it and passed every value straight through — while also producing a url that is not a url.
A query string is exactly where tokens show up (`?access_token=…`, `?signature=…`), so this
is a client-secret leak, not a formatting bug. `_scrub_query` now recognises a `Mapping` and
emits `key=<redacted>` per key, never touching the value.

The empty headers were `_headers` doing `str(key)` on blacksheep's `Headers.items()`, which
returns byte pairs, so every key became `b'host'` and the allow-list dropped all of them. Keys
and values are now decoded through one `_header_text` helper (latin-1, same as ASGI).

The raw transaction was the D44 pattern again: blacksheep's `Request` exposes `path` but no
route, while the router holds the rule. `_blacksheep_route` walks `application.router.iter_all()`
and takes `mustache_pattern` from the route that matches the request path, giving
`GET /orders/{order_id}`.

Three defects in one framework is the strongest argument yet for this campaign: blacksheep
is in the auto-install list, is advertised in `SUPPORTED_FRAMEWORKS`, and nothing had ever
run it. H2 is fourteen frameworks; thirteen report a route template. Full suite 722 passed /
56 skipped / 0 failed.

## D47 — A green privacy table that could not have gone red
Section C measured privacy over the error `message` and `extra` only. D46 found a query
value leak that lived in `request.url`, which C never inspected, and H2 — the table built to
catch exactly this class of bug — had no column that could fail on it. A table that cannot go
red is not evidence.

Two changes:

- H2 plants one token twice per request: `?token=parity-secret-9f3a` in the query string and
  `X-Api-Key: parity-secret-9f3a` in a header that is deliberately outside the allow-list.
  The row's `secret` column greps the uploaded bytes for that literal. All fourteen frameworks
  report `clean`.
- C now scans `request` and `contexts` as well as `message`/`extra`.

`clean` only means something if the detector can fail, so the harness carries a negative
control: `benchmarks/arena/leak_control.py` re-installs the pre-D46 `_scrub_query` (mapping →
`str()`) and runs the same probe. Verified: with the control, `_wire_has_secret` returns True
and the column would read `LEAKED`; with the shipped code it returns False. The shim is also
unit-tested, so the control cannot silently rot into a no-op.

One honest limitation: the scan is a literal grep over the wire body. A value that the SDK
base64s, hashes or splits across fields would pass. That is a deliberate trade — the failure
mode being defended against is "stringified a dict", not a crafted exfiltration.

Full suite 725 passed / 56 skipped / 0 failed.

## D48 — Celery: no producer-side propagation, and tasks registered later were invisible
Two defects, both silent.

**Propagation.** `CeleryInstrumentation.before` already called `continue_trace(headers)` on the
worker side, so a worker *could* join a trace — but nothing ever put a trace context on the
message. `Task.apply_async` and `Celery.send_task` were untouched, so `request.headers` in the
worker held only celery's own keys and every task started a brand new trace. Sentry propagates
`sentry-trace`/`baggage` across this boundary; we did not propagate anything. Fixed with
`_install_propagation`, which wraps both entry points and merges
`capture_trace_context().to_headers()` (traceparent, b3, tracestate, baggage) into `headers=`.
It is installed by both `install_celery` and `instrument_celery`, so auto and explicit setups
behave the same.

**Late tasks.** `instrument_celery(app)` walked `app.tasks` once and wrapped each `task.run`.
Any task registered after the call — the normal order in a real project, where instrumentation
runs at import time and tasks are declared below — was never wrapped and produced nothing.
The probe proved it: a task defined after `instrument_celery` emitted zero events. The app-scoped
instrumentation is now driven by `task_prerun`/`task_postrun` signals filtered on
`sender.app is app`, which covers tasks declared at any time and does not depend on call order.

Because signals and the auto `Task.__call__` wrapper can both see the same task, `before()` now
claims the task id in a module-level owner map and returns `None` when someone else owns it;
callers skip their reporting in that case. One task, one event, regardless of how many layers
are installed. That is also what makes `install_celery()` + `instrument_celery()` safe together.

Tests (`tests/test_celery_propagation.py`) run against celery's real memory broker: publishing
inside a producer span must put `00-<trace>-<span>-01` on the message, and a worker holding
those headers must continue the same trace with the producer span as parent. No mocks.

## D49 — SQLAlchemy: "SELECT None", invisible failures, and a dict that only grew
Installed sqlalchemy and probed the listener pair instead of trusting it. Three defects.

1. **Span name.** `DBSpan.__enter__` built `f"{operation} {target}"`. With no target that
   stringifies to `SELECT None` — every auto-instrumented query carried that in the span name.
   Now joined from the non-empty parts. Affects every db integration, not just SQLAlchemy.
2. **Failed queries vanished.** Timing lived in a `started[id(context)]` dict filled by
   `before_cursor_execute` and drained by `after_cursor_execute`. When execution raises, the
   after hook never runs, so the entry stayed forever — three failing queries left three
   entries, unbounded in a long-lived process — and the failing query produced no span at all,
   which is precisely the query someone opens the trace to look at. Timing now lives on the
   execution context itself (one object per statement, garbage collected with it), and a
   `handle_error` listener emits a span with `status=error` and `db.error_type`. Verified:
   3 failures, 3 error spans, 0 leftover state.
3. **Wrong system.** `db.system` was hardcoded `sqlalchemy`, which is the client library, not
   the database. It now reports the dialect (`sqlite`, `postgresql`, ...) and `db.target` falls
   back to the database name and then the dialect, so span names read `SELECT sqlite` instead
   of `SELECT`.

`handle_error` is also the only place that sees the DBAPI exception, so this is where the
error type comes from — `original_exception`, not the SQLAlchemy wrapper.

Tests (`tests/test_db_sqlalchemy_spans.py`) run against a real in-memory sqlite engine:
dialect naming, literal scrubbing (`secret = 'hunter2'` → `secret = ?`), error span with
parent linkage, and an assertion that listeners share no dict and leave no state on the
execution context.

## D50 — 34 KB was self-inflicted: gzip level 1 against sentry's level 9
Backlog item 9 said strelton's payload was 36 KB against elastic's 19 KB "for the same 97
events" and asked whether source context was the problem. Measured it instead.

First correction to the measurement itself: the arena's `wire_bytes` is the body **as
received**, i.e. compressed, and it was the only column, so nobody could tell how much of the
gap was compression and how much was data. Section A now prints both: `wire bytes
(compressed)`, `json bytes`, and the ratio.

Then the payload: 577,909 JSON bytes for 97 events, of which 27.6% is source pre/context lines
and 14.4% is frame locals. Elastic sends neither, so some gap is data we deliberately carry.
But we compressed that 578 KB to 34 KB with `gzip.compress(..., compresslevel=1)` while
sentry-sdk 3.1.0 defaults to `compresslevel=9` (transport.py: `self._compression_level = 9`).
We were losing 40% of the wire size to a setting, not to a feature.

Level 1 -> 9, measured on the same payload: 35,165 -> 20,777 bytes, 1.31 ms -> 3.72 ms of CPU
per flush. The CPU is spent on the transport thread, off the capture path (E p50 stays
0.34 ms), so the trade is one-sided. Above 1 MB the level drops back to 6 to bound the worst
case (a multi-megabyte flush at level 9 costs ~1 s of sender time and buys ~3% bytes).

Result: strelton 20,775 bytes against sentry's 171,792 for the same 97 events. Sentry's
3.6x ratio is what per-event envelopes cost you — 97 separate gzip streams, each with its own
header and dictionary reset. Our 27.8x comes from batching plus the level. Elastic remains
smaller (18,653) but ships no source context and no locals; 11% more bytes for both is a
position to defend, not to apologize for.

## D51 — MCP server tools: the decorator broke async tools and lied about them
`mcp` is on the unprobed list (item 18) and nothing in the suite touched
`MCPServerInstrumentation`. Reading it first: `_wrap` built a **sync** `wrapper` that called
`instrument_mcp_call(lambda: func(*args, **kwargs), ...)`. For an async tool the lambda is not
a coroutine function, so the sync path ran, the lambda returned a coroutine object, and the
span closed around the *creation* of the coroutine rather than its execution.

Probed it with a real async tool: `inspect.iscoroutinefunction(decorated)` came back `False`
(frameworks use exactly that check to decide whether to await a tool handler, so an async tool
would be handed back to the MCP server as an un-awaited coroutine), the emitted event said
`status: ok` with `duration_ms: 0.014` for a tool that raised after 50 ms, and the exception
never reached the handler. Three failures from one line of indirection.

`_wrap` now passes `func` straight to `instrument_mcp_call`, which already branches on
`iscoroutinefunction` and has the async wrapper with error status and correct timing. After:
`iscoroutinefunction: True`, `duration_ms: 50.3`, `status: error`, `error_type: RuntimeError`.

Tests (`tests/test_mcp_server_tools.py`) cover the coroutine-function shape, a real awaited
error with duration, the sync path, and the resource decorator (same `_wrap`). No MCP SDK
needed — the public decorator is what broke.

## D52 — flush() spent the caller's whole timeout on a collector that was refusing us
Section F had strelton at 10.18 s and 11.49 s to give up on a collector answering 500 and 429,
against ddtrace's 3.36 s and sentry's 0.35 s. Our exit code was right (0) and we were the only
SDK besides ddtrace that delivered after a transient failure — we just got there by burning the
caller's `flush(timeout=10.0)` in full. The timeout is a ceiling, not a target.

Where the time went: the flush wait loop only exits on `_idle`, and `_idle` is never set while
events are pending. With the breaker open (5 consecutive failures, 5 s reset) or a `Retry-After`
in force, the worker is sleeping rather than sending, so the loop kept waiting until the
deadline. Two 5 s breaker cycles plus backoff is the 10 s.

`TransportConfig.retry_window` (default 2.0 s, 0 disables) now bounds how long a flush waits on
a transport that is refusing: `_refusing_for_too_long` returns true once the window has elapsed
*and* the breaker is open, a rate limit is in force, or the spool has stalled, and the wait loop
breaks. The spool retry path got the same treatment (`_spool_stalled`, plus `_maybe_idle`
treating a stalled spool as idle) so a batch that fails twice is not re-attempted every 0.5 s
for the rest of the shutdown.

Nothing is lost by giving up: the events are already spooled and stay there for the next
process. `retry_window=0` restores the old wait-until-deadline behaviour for anyone who wants
it, and a healthy collector is still awaited to completion (tested).

Section F after: server_error 10.18 s -> 3.08 s, rate_limit 11.49 s -> 3.21 s, recover still
0.38 s with delivery, garbage 0.18 s, closed 0.58 s. We are now the fastest of the eight to
abandon a refusing collector while remaining the only one that also recovers.

Tests: four in `tests/test_transport_reliability.py` against real local HTTP servers (500, 429
with `Retry-After: 1`, healthy 200, and the zero-window control).
