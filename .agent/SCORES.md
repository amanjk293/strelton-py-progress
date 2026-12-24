# Arena scores

generated 2026-12-24 13:11:05 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Full nine-target run at 2026-12-24 13:11 on `redaction/platform-tokens` (`d18363c4`: worker batch
release; the 12:41 run before it added the stack source-context fix). One run, one machine.

Where strelton stands, per section:
- D memory: **moved 40% this cycle and still loses the column**. rss delta 2.57 MB against sentry
  0.62, elastic 0.53, honeybadger 0.04, rollbar/ddtrace/otel 0.00 (bugsnag 44.21). It was 4.28 MB
  at 12:41: idle workers were pinning the last batch they sent, 235 events in four batches. peak
  0.84 MB / 3 kB per event, level with sentry. gc collections 7 vs sentry 3. What remains is
  allocator high-water, insensitive to source context, locals or breadcrumbs (2.26-2.65 MB with
  any of them off) and bounded (1200 captures plateau at 38.0 MB). NEXT 22b has the next lead.
- E performance: **first in both scenarios**. repeat 0.199 ms / 4444 ev/s, unique 0.122 ms /
  7748 ev/s; otel and ddtrace next at 0.164-0.409, sentry 1.2 / 0.56. p99 leads too (0.557,
  0.244). Repeat p50 varies 0.195-0.199 run to run; unique 0.122-0.123.
- A capture: 97/97 at 21357 bytes / 27.1x, best ratio in the field (elastic 19.2x at 91/97, sentry
  3.6x at 172 kB, the rest 1.0x). Ratio ranges 23.9x-27.1x across runs with the number of POSTs the
  batcher emits, not with payload size (json bytes flat at ~578 kB).
- A2 coverage: 13/13 categories complete; only sentry matches. The other six miss `warning`.
- B debug value: 100% on every field except `request` (see the notes).
- C privacy: no secrets leaked, 10 events masked, 6/6 safe text kept; every competitor leaks all
  12 planted secret kinds.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.36 s vs
  3 attempts, 0 delivered) and survives all five collector failure modes with exit 0.
- G setup: import 6 ms, fastest of the nine; 1.3 MB sdk / 2.1 MB deps / 7 dists. First event
  152 ms is init-bound and remains the one column behind the field (bugsnag 84). Parked: D65.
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
| strelton | 97/97 | 97 | 21357 | 577727 | 27.1x | 0 |  |
| sentry | 97/97 | 97 | 171769 | 626928 | 3.6x | 0 |  |
| rollbar | 91/97 | 97 | 205468 | 205468 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301296 | 301296 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18669 | 359095 | 19.2x | 0 |  |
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
| strelton | 300 | 2.57 | 31.3 | 0.84 | 3 | 7 |
| sentry | 300 | 0.62 | 40.3 | 0.92 | 3 | 3 |
| rollbar | 300 | 0.00 | 46.0 | 0.11 | 0 | 1 |
| bugsnag | 300 | 44.21 | 46.6 | 0.96 | 3 | 24 |
| honeybadger | 300 | 0.04 | 30.0 | 0.11 | 0 | 1 |
| elastic | 300 | 0.53 | 36.6 | 0.67 | 2 | 2 |
| ddtrace | 300 | 0.00 | 44.1 | 0.04 | 0 | 1 |
| otel | 300 | 0.00 | 37.8 | 0.05 | 0 | 1 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.199 | 0.557 | 0.225 | 4444 | 3 | 0.194-0.199 |
| strelton | unique | 0.122 | 0.244 | 0.129 | 7748 | 3 | 0.122-0.123 |
| sentry | repeat | 1.197 | 2.168 | 1.276 | 784 | 3 | 1.185-1.203 |
| sentry | unique | 0.549 | 0.778 | 0.556 | 1800 | 3 | 0.540-0.551 |
| rollbar | repeat | 49.983 | 57.930 | 49.823 | 20 | 3 | 49.972-49.992 |
| rollbar | unique | 48.041 | 55.039 | 48.431 | 21 | 3 | 48.004-48.045 |
| bugsnag | repeat | 3.245 | 17.415 | 4.617 | 217 | 3 | 3.111-3.381 |
| bugsnag | unique | 3.100 | 18.286 | 4.392 | 228 | 3 | 3.045-3.137 |
| honeybadger | repeat | 1.127 | 1.448 | 1.143 | 875 | 3 | 1.127-1.154 |
| honeybadger | unique | 0.805 | 1.000 | 0.821 | 1218 | 3 | 0.798-0.827 |
| elastic | repeat | 1.623 | 2.868 | 1.606 | 623 | 3 | 1.597-1.672 |
| elastic | unique | 1.338 | 2.373 | 1.329 | 752 | 3 | 1.283-1.339 |
| ddtrace | repeat | 0.407 | 0.641 | 0.418 | 2392 | 3 | 0.405-0.409 |
| ddtrace | unique | 0.160 | 0.245 | 0.169 | 5933 | 3 | 0.159-0.162 |
| otel | repeat | 0.403 | 0.619 | 0.413 | 2422 | 3 | 0.401-0.404 |
| otel | unique | 0.166 | 0.258 | 0.173 | 5796 | 3 | 0.160-0.180 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.31 | none |
| strelton | server_error | 0 | 16 | 0 | 2.97 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.21 | none |
| strelton | garbage | 0 | 1 | 1 | 0.17 | none |
| strelton | closed | 0 | 10 | 0 | 0.67 | none |
| sentry | recover | 0 | 3 | 0 | 0.36 | none |
| sentry | server_error | 0 | 3 | 0 | 0.35 | none |
| sentry | rate_limit | 0 | 1 | 0 | 0.31 | none |
| sentry | garbage | 0 | 1 | 1 | 0.3 | none |
| sentry | closed | 0 | 3 | 0 | 0.32 | none |
| rollbar | recover | 0 | 1 | 0 | 0.36 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.37 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.39 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798117654, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.43 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.39 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.11 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.19 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.19 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.48 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.51 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.49 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.49 | none |
| elastic | closed | 0 | 5 | 0 | 1.49 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.36 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:42659/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:39831/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.25 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:45967/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.21 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.2 | none |
| otel | closed | 0 | 8 | 0 | 6.96 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 152 | 176 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 156 | 281 | 317 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 139 | 320 | 364 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 84 | 97 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 45 | 163 | 179 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 96 | 237 | 1484 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 201 | 229 | 254 | 29.5 | 3.6 | 14 | 0 | none |
| otel | 108 | 163 | 193 | 0.5 | 9.4 | 29 | 0 | none |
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

- strelton's D rss delta fell from 4.28 MB to ~2.55 MB once each idle worker stopped pinning the last batch it sent (it kept `workers x batch_size` event dicts alive: 235 events in four batches, measured by walking the heap). The remaining growth is insensitive to source context, locals and breadcrumbs (2.26-2.65 MB with any of them off), so it is allocator high-water rather than a feature cost, and it is bounded: a six-round 1200-capture probe plateaus at 38.0 MB and `malloc_trim` recovers only 0.5 MB of it.
- D captures 300 unique errors after a 30-event warmup, with tracemalloc on for `peak`. Rows where an SDK buffers instead of building an event (rollbar, honeybadger, ddtrace, otel) show a real cost but not a comparable per-event one. The rss delta is not a leak indicator: a six-round, 1200-capture probe plateaus at 38.0 MB and a no-tracemalloc run reproduces 4.35 MB for strelton against 0.97 MB for sentry.
- H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column compares integrations rather than manual capture calls: strelton's WSGI middleware, sentry's auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, `bugsnag.flask.handle_exceptions`, `elasticapm.contrib.flask.ElasticAPM` (sharing the adapter's client), honeybadger's `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and `ddtrace.patch(flask=True)` from the adapter's init. What each reports is then its own behaviour: bugsnag, honeybadger and ddtrace emit nothing for a flask-handled 500, elastic emits an event with no request context, rollbar omits the query string, otel omits headers (its flask instrumentation does not capture them in 0.67b2).
- otel's request context is rebuilt by the decoder from the http semantic conventions (`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`, `http.request.header.*` -> headers); before that change the decoder hard-coded `request: None` and scored otel 0 here regardless of what it sent.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule (cherrypy dispatches to `default(*args)`). tornado reports the matched rule as regex text, which is the closest it gets.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn -> collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn -> exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
