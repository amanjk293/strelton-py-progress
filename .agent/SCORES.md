# Arena scores

generated 2026-12-24 11:51:33 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Full nine-target run at 2026-12-24 11:51 on `redaction/platform-tokens` (SDK commit `d748998a`,
arena commit that adds the `instrument_app` hook). One run, one machine, the pins below.

Where strelton stands, per section:
- E performance: **first in both scenarios**. repeat 0.202 ms / 4622 ev/s, unique 0.126 ms /
  7366 ev/s. otel and ddtrace are next at 0.164-0.409; sentry 1.165 / 0.557. p99 also leads
  (0.451 repeat, 0.258 unique).
- A capture: 97/97 at 22735 bytes / 25.4x — still the best ratio in the field (elastic 19.2x at
  91/97; sentry 3.7x at 171551 bytes; rollbar, bugsnag, honeybadger, ddtrace, otel all 1.0x).
  The ratio moves 25.4x-27.1x between runs with the number of POSTs the batcher emits (3 or 4),
  not with payload size: json bytes are flat at ~578 kB.
- A2 coverage: 13/13 categories complete; only sentry matches. The other six miss `warning`.
- B debug value: 100% on every field except `request` (see the notes).
- C privacy: no secrets leaked, 10 events masked, 6/6 safe text kept; every competitor leaks all
  12 planted secret kinds.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.33 s vs
  3 attempts, 0 delivered) and survives all five collector failure modes with exit 0.
- G setup: import 6 ms, fastest of the nine; 1.3 MB sdk / 2.1 MB deps / 7 dists against ddtrace
  29.5 MB and otel 29 dists. First event 138 ms is init-bound (~112 ms) and is the one column
  behind the field (bugsnag 83). NEXT item 21 is parked: D65 shows relocation does not work.
- H: with every SDK's own flask integration enabled, four of eight produce an event. strelton and
  sentry carry all four fields (url, method, headers, query); rollbar drops query, otel drops
  headers, elastic carries no request context at all, and bugsnag, honeybadger and ddtrace
  produce no event even with their integration installed. strelton ties sentry for first and is
  ahead of the other six.
- H2: all fourteen auto-instrumented frameworks give one ValueError with full request context,
  a route template except cherrypy (path only) and tornado (regex text), and no leaked token.

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 22735 | 578132 | 25.4x | 0 |  |
| sentry | 97/97 | 97 | 171551 | 626934 | 3.7x | 0 |  |
| rollbar | 91/97 | 97 | 205475 | 205475 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301248 | 301248 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18653 | 359084 | 19.3x | 0 |  |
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

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.202 | 0.451 | 0.216 | 4622 | 3 | 0.202-0.209 |
| strelton | unique | 0.126 | 0.258 | 0.136 | 7366 | 3 | 0.124-0.127 |
| sentry | repeat | 1.165 | 2.040 | 1.239 | 807 | 3 | 1.162-1.178 |
| sentry | unique | 0.557 | 0.743 | 0.559 | 1789 | 3 | 0.541-0.564 |
| rollbar | repeat | 49.032 | 56.968 | 49.473 | 20 | 3 | 49.030-49.968 |
| rollbar | unique | 47.998 | 54.048 | 47.955 | 21 | 3 | 47.997-48.002 |
| bugsnag | repeat | 3.015 | 13.642 | 4.076 | 245 | 3 | 2.860-3.053 |
| bugsnag | unique | 2.912 | 13.392 | 3.915 | 255 | 3 | 2.873-2.967 |
| honeybadger | repeat | 1.118 | 1.491 | 1.133 | 883 | 3 | 1.108-1.121 |
| honeybadger | unique | 0.799 | 1.056 | 0.818 | 1223 | 3 | 0.797-0.799 |
| elastic | repeat | 1.632 | 3.151 | 1.630 | 613 | 3 | 1.619-1.642 |
| elastic | unique | 1.313 | 3.146 | 1.356 | 737 | 3 | 1.295-1.326 |
| ddtrace | repeat | 0.410 | 0.634 | 0.420 | 2384 | 3 | 0.404-0.412 |
| ddtrace | unique | 0.160 | 0.259 | 0.169 | 5923 | 3 | 0.160-0.166 |
| otel | repeat | 0.403 | 0.626 | 0.414 | 2416 | 3 | 0.402-0.415 |
| otel | unique | 0.163 | 0.277 | 0.175 | 5723 | 3 | 0.161-0.165 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.37 | none |
| strelton | server_error | 0 | 16 | 0 | 3.06 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.2 | none |
| strelton | garbage | 0 | 1 | 1 | 0.16 | none |
| strelton | closed | 0 | 10 | 0 | 0.56 | none |
| sentry | recover | 0 | 3 | 0 | 0.36 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | server_error | 0 | 3 | 0 | 0.36 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | rate_limit | 0 | 1 | 0 | 0.31 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | garbage | 0 | 1 | 1 | 0.32 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | closed | 0 | 3 | 0 | 0.31 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| rollbar | recover | 0 | 1 | 0 | 0.33 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.37 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.34 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798112935, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.35 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.34 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.09 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.09 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.19 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.47 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.47 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.49 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.47 | none |
| elastic | closed | 0 | 5 | 0 | 1.47 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.37 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:43077/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.39 | failed to send, dropping 1 traces to intake at http://127.0.0.1:40651/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.27 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.39 | failed to send, dropping 1 traces to intake at http://127.0.0.1:33953/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.2 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.2 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.19 | none |
| otel | closed | 0 | 8 | 0 | 6.7 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 138 | 156 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 154 | 277 | 312 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 127 | 301 | 331 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 90 | 104 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 44 | 166 | 184 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 89 | 238 | 1487 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 201 | 227 | 252 | 29.5 | 3.6 | 14 | 0 | none |
| otel | 109 | 168 | 195 | 0.5 | 9.4 | 29 | 0 | none |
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

- H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column is
  a comparison of integrations, not of manual capture calls: strelton's WSGI middleware, sentry's
  auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, `bugsnag.flask.handle_exceptions`,
  `elasticapm.contrib.flask.ElasticAPM` (sharing the adapter's client), honeybadger's
  `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and `ddtrace.patch(flask=True)` (already in
  the adapter's init). What each one then reports is its own behaviour: bugsnag, honeybadger and
  ddtrace still emit nothing for a 500 handled by flask, elastic emits an event with no request
  context, rollbar omits the query string, and otel omits headers (its flask instrumentation does
  not capture them in 0.67b2).
- otel's request context is rebuilt by the decoder from the http semantic conventions
  (`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`,
  `http.request.header.*` -> headers); before that change the decoder hard-coded `request: None`
  and scored otel 0 here regardless of what it sent.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule (cherrypy dispatches to `default(*args)`). tornado reports the matched rule as regex text, which is the closest it gets.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn → collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn → exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
