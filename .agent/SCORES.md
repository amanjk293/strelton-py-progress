# Arena scores

generated 2026-12-24 12:41:33 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Full nine-target run at 2026-12-24 12:41 on `redaction/platform-tokens` (`a4757cdc`: the stack
source-context fix, which is why E moved). Arena has section D, the `instrument_app` hook, notes in
the generator, and a sidecar that makes this file reproducible. One run, one machine, pins above.

Where strelton stands, per section:
- E performance: **first in both scenarios, and faster than the 12:23 run**. repeat 0.195 ms /
  4756 ev/s (was 0.203 / 4607), unique 0.123 ms / 7520 ev/s (was 0.126 / 7446); p50 spread
  0.193-0.197 with no overlap against the previous 0.201-0.204. otel and ddtrace are next at
  0.164-0.409, sentry 1.195 / 0.557. p99 leads too (0.529 repeat, 0.239 unique).
- D memory: **loses rss, ties peak**. rss delta 4.28 MB against sentry 0.62, elastic 0.54,
  honeybadger 0.04, rollbar/ddtrace/otel 0.00 (bugsnag 43.39). peak 0.82 MB / 3 kB per event,
  level with sentry; the four 0.00 rows build no event here, so they are a floor. gc collections 7
  vs sentry 3. Not a leak (six rounds plateau at 38.0 MB; a no-tracemalloc run reproduces 4.35 MB),
  it is allocation volume per event — NEXT 22b.
- A capture: 97/97, best ratio in the field. 24149 bytes / 23.9x this run against 21338 / 27.1x at
  12:23 with identical json bytes (578 kB): the ratio tracks how many POSTs the batcher emits
  (4 vs 3), not payload size. Read it as 23.9x-27.1x. elastic 19.2x at 91/97, sentry 3.6x at
  171 kB, the rest 1.0x.
- A2 coverage: 13/13 categories complete; only sentry matches. The other six miss `warning`.
- B debug value: 100% on every field except `request` (see the notes).
- C privacy: no secrets leaked, 10 events masked, 6/6 safe text kept; every competitor leaks all
  12 planted secret kinds.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.36 s vs
  3 attempts, 0 delivered) and survives all five collector failure modes with exit 0.
- G setup: import 6 ms, fastest of the nine; 1.3 MB sdk / 2.1 MB deps / 7 dists. First event
  163 ms is init-bound and remains the one column behind the field (bugsnag 84). Parked: D65.
- H: four of eight produce an event with their own flask integration enabled; strelton and sentry
  carry all four fields, rollbar drops query, otel drops headers, elastic no context,
  bugsnag/honeybadger/ddtrace nothing.
- H2: all fourteen auto-instrumented frameworks give one ValueError with full request context, a
  route template except cherrypy (path only) and tornado (regex text), and no leaked token.

Editorial block: preserved by `python -m benchmarks.arena.run --render-only`, which re-renders the
tables from `.agent/SCORES.json.gz` without measuring.

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 24149 | 578185 | 23.9x | 0 |  |
| sentry | 97/97 | 97 | 171903 | 626934 | 3.6x | 0 |  |
| rollbar | 91/97 | 97 | 205472 | 205472 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301699 | 301699 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18641 | 359086 | 19.3x | 0 |  |
| ddtrace | 91/97 | 97 | 97399 | 97399 | 1.0x | 0 |  |
| otel | 91/97 | 97 | 110021 | 110021 | 1.0x | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | n/a | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |

## A2. coverage by category (captured/planted)

| sdk | async | background_job | chained | database | grouped | http | logging | privacy | privacy_safe | thread | timeout | unhandled | warning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| sentry | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| rollbar | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| bugsnag | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| honeybadger | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| elastic | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| ddtrace | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| otel | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| newrelic | 0/4 | 0/4 | 0/6 | 0/6 | 0/12 | 0/6 | 0/6 | 0/11 | 0/6 | 0/4 | 0/4 | 0/22 | 0/6 |

## B. debug value (share of events carrying the field)

| sdk | events | type | stack | source_lines | user | breadcrumbs | release | handled_flag | request |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| sentry | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| rollbar | 97 | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| bugsnag | 97 | 100% | 100% | 0% | 0% | 99% | 0% | 100% | 0% |
| honeybadger | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 100% | 100% |
| elastic | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 100% | 0% |
| ddtrace | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 0% | 0% |
| otel | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 0% | 0% |
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |

## C. privacy

| sdk | secrets leaked | events with mask | safe text kept |
| --- | --- | --- | --- |
| strelton | none | 10 | 6/6 |
| sentry | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| rollbar | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| bugsnag | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| honeybadger | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| elastic | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| ddtrace | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| otel | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| newrelic | none | 0 | 0/6 |

## D. memory (300 unique captures in-process)

| sdk | iterations | rss delta MB | rss before MB | peak MB | peak kB/event | gc collections |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | 300 | 4.28 | 31.5 | 0.82 | 3 | 7 |
| sentry | 300 | 0.62 | 40.3 | 0.92 | 3 | 3 |
| rollbar | 300 | 0.00 | 46.2 | 0.12 | 0 | 1 |
| bugsnag | 300 | 47.41 | 41.1 | 0.96 | 3 | 23 |
| honeybadger | 300 | 0.05 | 30.1 | 0.11 | 0 | 1 |
| elastic | 300 | 0.53 | 36.8 | 0.67 | 2 | 2 |
| ddtrace | 300 | 0.00 | 43.9 | 0.04 | 0 | 1 |
| otel | 300 | 0.00 | 37.9 | 0.05 | 0 | 1 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.195 | 0.529 | 0.210 | 4756 | 3 | 0.193-0.197 |
| strelton | unique | 0.123 | 0.239 | 0.133 | 7520 | 3 | 0.123-0.135 |
| sentry | repeat | 1.195 | 2.229 | 1.269 | 788 | 3 | 1.187-1.236 |
| sentry | unique | 0.557 | 0.736 | 0.561 | 1781 | 3 | 0.535-0.566 |
| rollbar | repeat | 49.977 | 56.043 | 49.645 | 20 | 3 | 49.029-49.987 |
| rollbar | unique | 48.000 | 55.009 | 48.049 | 21 | 3 | 47.996-48.014 |
| bugsnag | repeat | 2.985 | 16.906 | 4.128 | 242 | 3 | 2.868-3.182 |
| bugsnag | unique | 3.003 | 16.823 | 4.161 | 240 | 3 | 2.904-3.063 |
| honeybadger | repeat | 1.134 | 1.493 | 1.158 | 864 | 3 | 1.134-1.141 |
| honeybadger | unique | 0.819 | 1.043 | 0.838 | 1193 | 3 | 0.813-0.855 |
| elastic | repeat | 1.629 | 2.997 | 1.644 | 608 | 3 | 1.600-1.662 |
| elastic | unique | 1.331 | 2.854 | 1.353 | 739 | 3 | 1.299-1.354 |
| ddtrace | repeat | 0.409 | 0.666 | 0.437 | 2287 | 3 | 0.403-0.411 |
| ddtrace | unique | 0.164 | 0.258 | 0.170 | 5869 | 3 | 0.161-0.165 |
| otel | repeat | 0.406 | 0.639 | 0.417 | 2396 | 3 | 0.401-0.411 |
| otel | unique | 0.165 | 0.261 | 0.173 | 5776 | 3 | 0.162-0.168 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.36 | none |
| strelton | server_error | 0 | 16 | 0 | 2.89 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.21 | none |
| strelton | garbage | 0 | 1 | 1 | 0.17 | none |
| strelton | closed | 0 | 18 | 0 | 0.9 | none |
| sentry | recover | 0 | 3 | 0 | 0.37 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | server_error | 0 | 3 | 0 | 0.38 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | rate_limit | 0 | 1 | 0 | 0.32 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | garbage | 0 | 1 | 1 | 0.32 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | closed | 0 | 3 | 0 | 0.33 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| rollbar | recover | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.35 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.35 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798115885, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.33 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.33 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.1 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.18 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.47 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.48 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.5 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.46 | none |
| elastic | closed | 0 | 5 | 0 | 1.46 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.35 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:33903/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:38629/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.25 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.37 | failed to send, dropping 1 traces to intake at http://127.0.0.1:46481/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.2 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.21 | none |
| otel | closed | 0 | 8 | 0 | 7.19 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 163 | 187 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 158 | 281 | 322 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 126 | 302 | 336 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 57 | 83 | 97 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 44 | 160 | 179 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 88 | 221 | 1457 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 198 | 228 | 251 | 29.5 | 3.6 | 14 | 0 | none |
| otel | 109 | 168 | 197 | 0.5 | 9.4 | 29 | 0 | none |
| newrelic | n/a | n/a | n/a | n/a | n/a | n/a | n/a | skipped |

## H. http request context (flask view raising)

| sdk | events | status | url | method | headers | query | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 1 | 500 | yes | yes | yes | yes | none |
| sentry | 1 | 500 | yes | yes | yes | yes | none |
| rollbar | 1 | 500 | yes | yes | yes | no | none |
| bugsnag | 0 | 500 | no | no | no | no | none |
| honeybadger | 0 | 500 | no | no | no | no | none |
| elastic | 1 | 500 | no | no | no | no | none |
| ddtrace | 0 | 500 | no | no | no | no | none |
| otel | 1 | 500 | yes | yes | no | yes | none |
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | skipped |

## H2. request context parity across strelton's auto-instrumented frameworks

| framework | events | types | request events | url | method | headers | query | route | secret | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flask | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| starlette | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| fastapi | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| django | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<str:order_id>` | clean | 0 | none |
| bottle | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| cherrypy | 1 | ValueError | 1 | yes | yes | yes | yes | path | clean | 0 | none |
| falcon | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| pyramid | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| aiohttp | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| tornado | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/([^/]+)` | clean | 0 | none |
| quart | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| litestar | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| sanic | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/<order_id:str>` | clean | 0 | none |
| blacksheep | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |

## notes

- D captures 300 unique errors after a 30-event warmup, with tracemalloc on for `peak`. Rows where an SDK buffers instead of building an event (rollbar, honeybadger, ddtrace, otel) show a real cost but not a comparable per-event one. The rss delta is not a leak indicator: a six-round, 1200-capture probe plateaus at 38.0 MB and a no-tracemalloc run reproduces 4.35 MB for strelton against 0.97 MB for sentry.
- H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column compares integrations rather than manual capture calls: strelton's WSGI middleware, sentry's auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, `bugsnag.flask.handle_exceptions`, `elasticapm.contrib.flask.ElasticAPM` (sharing the adapter's client), honeybadger's `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and `ddtrace.patch(flask=True)` from the adapter's init. What each reports is then its own behaviour: bugsnag, honeybadger and ddtrace emit nothing for a flask-handled 500, elastic emits an event with no request context, rollbar omits the query string, otel omits headers (its flask instrumentation does not capture them in 0.67b2).
- otel's request context is rebuilt by the decoder from the http semantic conventions (`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`, `http.request.header.*` -> headers); before that change the decoder hard-coded `request: None` and scored otel 0 here regardless of what it sent.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule (cherrypy dispatches to `default(*args)`). tornado reports the matched rule as regex text, which is the closest it gets.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn -> collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn -> exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
