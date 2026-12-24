# Arena scores

generated 2026-12-24 16:19:04 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 21336 | 577907 | 27.1x | 0 |  |
| sentry | 97/97 | 97 | 171827 | 626937 | 3.6x | 0 |  |
| rollbar | 91/97 | 97 | 205486 | 205486 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301445 | 301445 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18651 | 359097 | 19.3x | 0 |  |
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
| strelton | 300 | 0.86 | 31.1 | 0.77 | 3 | 7 |
| sentry | 300 | 0.62 | 40.3 | 0.92 | 3 | 3 |
| rollbar | 300 | 0.00 | 46.3 | 0.12 | 0 | 1 |
| bugsnag | 300 | 54.82 | 45.6 | 0.94 | 3 | 24 |
| honeybadger | 300 | 0.05 | 30.1 | 0.11 | 0 | 1 |
| elastic | 300 | 0.53 | 37.4 | 0.67 | 2 | 2 |
| ddtrace | 300 | 0.00 | 44.1 | 0.04 | 0 | 1 |
| otel | 300 | 0.00 | 37.8 | 0.05 | 0 | 1 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.192 | 0.414 | 0.205 | 4878 | 3 | 0.191-0.192 |
| strelton | unique | 0.128 | 0.232 | 0.134 | 7489 | 3 | 0.125-0.129 |
| sentry | repeat | 1.160 | 1.990 | 1.209 | 827 | 3 | 1.156-1.165 |
| sentry | unique | 0.543 | 0.796 | 0.553 | 1809 | 3 | 0.538-0.549 |
| rollbar | repeat | 49.054 | 56.958 | 49.464 | 20 | 3 | 49.017-49.945 |
| rollbar | unique | 48.002 | 54.992 | 48.033 | 21 | 3 | 47.999-48.003 |
| bugsnag | repeat | 3.092 | 15.331 | 4.164 | 240 | 3 | 2.997-3.176 |
| bugsnag | unique | 3.028 | 16.777 | 4.096 | 244 | 3 | 3.006-3.129 |
| honeybadger | repeat | 1.120 | 1.448 | 1.140 | 877 | 3 | 1.117-1.121 |
| honeybadger | unique | 0.816 | 1.039 | 0.828 | 1207 | 3 | 0.805-0.908 |
| elastic | repeat | 1.637 | 3.125 | 1.655 | 604 | 3 | 1.608-1.637 |
| elastic | unique | 1.300 | 2.633 | 1.312 | 762 | 3 | 1.276-1.318 |
| ddtrace | repeat | 0.406 | 0.644 | 0.414 | 2415 | 3 | 0.404-0.412 |
| ddtrace | unique | 0.163 | 0.240 | 0.169 | 5926 | 3 | 0.163-0.164 |
| otel | repeat | 0.405 | 0.684 | 0.423 | 2363 | 3 | 0.404-0.405 |
| otel | unique | 0.166 | 0.233 | 0.173 | 5784 | 3 | 0.164-0.168 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.35 | none |
| strelton | server_error | 0 | 16 | 0 | 3.04 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.19 | none |
| strelton | garbage | 0 | 1 | 1 | 0.15 | none |
| strelton | closed | 0 | 10 | 0 | 0.54 | none |
| sentry | recover | 0 | 3 | 0 | 0.35 | none |
| sentry | server_error | 0 | 3 | 0 | 0.36 | none |
| sentry | rate_limit | 0 | 1 | 0 | 0.31 | none |
| sentry | garbage | 0 | 1 | 1 | 0.31 | none |
| sentry | closed | 0 | 3 | 0 | 0.31 | none |
| rollbar | recover | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.35 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.36 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798128935, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.34 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.34 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.1 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.2 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.46 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.46 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.48 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.46 | none |
| elastic | closed | 0 | 5 | 0 | 1.46 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.35 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:42875/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:35719/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.25 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:44657/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.2 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.19 | none |
| otel | closed | 0 | 8 | 0 | 8.4 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 138 | 156 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 153 | 276 | 305 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 125 | 306 | 338 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 83 | 96 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 45 | 161 | 179 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 87 | 223 | 1460 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 198 | 224 | 249 | 29.5 | 3.6 | 14 | 0 | none |
| otel | 110 | 165 | 189 | 0.5 | 9.4 | 29 | 0 | none |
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
| cherrypy | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| falcon | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| pyramid | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| aiohttp | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| tornado | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{arg}` | clean | 0 | none |
| quart | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| litestar | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| sanic | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/<order_id:str>` | clean | 0 | none |
| blacksheep | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |

## notes

- strelton's D rss delta tracks how many event dicts are in flight, which is `workers x batch_size`. It started this cycle at 4.28 MB: idle workers pinned the batch they had just sent, 235 events in four batches, found by walking the heap and bisecting with `batch_size=1`. Releasing that and shipping one worker instead of four took it to 0.85 MB, with peak 0.77 MB — the lowest of any SDK here that delivers an event. Halving the batch instead buys less: 32 measures 1.4 MB and 16 measures 0.5, but each halving doubles the POST count and A's ratio falls with it (27.1x, 25.3x, 20.1x), so the defaults protect A.
- D captures 300 unique errors after a 30-event warmup, with tracemalloc on for `peak`. Rows where an SDK buffers instead of building an event (rollbar, honeybadger, ddtrace, otel) show a real cost but not a comparable per-event one. The rss delta is not a leak indicator: a six-round, 1200-capture probe plateaus at 38.0 MB and a no-tracemalloc run reproduces 4.35 MB for strelton against 0.97 MB for sentry.
- H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column compares integrations rather than manual capture calls: strelton's WSGI middleware, sentry's auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, `bugsnag.flask.handle_exceptions`, `elasticapm.contrib.flask.ElasticAPM` (sharing the adapter's client), honeybadger's `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and `ddtrace.patch(flask=True)` from the adapter's init. What each reports is then its own behaviour: bugsnag, honeybadger and ddtrace emit nothing for a flask-handled 500, elastic emits an event with no request context, rollbar omits the query string, otel omits headers (its flask instrumentation does not capture them in 0.67b2).
- otel's request context is rebuilt by the decoder from the http semantic conventions (`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`, `http.request.header.*` -> headers); before that change the decoder hard-coded `request: None` and scored otel 0 here regardless of what it sent.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule to report. tornado and cherrypy have no rule table at all: the first reports the matched regex with its groups named after nothing, so the SDK names positional groups `{arg}`/`{arg2}`; the second dispatches over an object tree, so the SDK rebuilds the template from the handler it called and the segments it passed as arguments.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn -> collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn -> exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
