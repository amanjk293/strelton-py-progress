# Arena scores

generated 2026-12-24 11:32:45 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Full nine-target run at 2026-12-24 11:32 on `d748998a` (`redaction/platform-tokens`): D59 import
cost, D63/D64 locals cap, caller-policy fix, and the D65 experiment plus its revert. One run, one
machine, the pins below — nothing here is spliced from another run.

Where strelton stands, per section:
- E performance: **first in both scenarios**. repeat 0.203 ms / 4568 ev/s, unique 0.125 ms /
  7484 ev/s. otel 0.409 / 0.164 and ddtrace 0.401 / 0.164 — 2.0x on repeat, 24% ahead on unique.
  p99 too: 0.430 repeat and 0.244 unique against otel 0.675 / 0.299. sentry 1.186 / 0.554,
  honeybadger 1.124 / 0.801.
- A capture: 97/97 at 21339 bytes / 27.1x — best ratio in the field (elastic 19.2x but 91/97;
  sentry 3.6x at 171765 bytes; rollbar, bugsnag, honeybadger, ddtrace and otel all 1.0x).
- A2 coverage: 13/13 categories complete, only sentry matches; the other six miss `warning` (0/6)
  and nothing else.
- B debug value: 100% on every field except `request`, where we and sentry both show 0% because
  the planted failures are not HTTP requests. See the notes — honeybadger's 100% there is an
  empty stub (`payload.get("request") or {}`), not captured context.
- C privacy: no secrets leaked, 10 events masked, 6/6 safe text kept. Every competitor leaks all
  12 planted secret kinds.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.33 s vs
  3 attempts, 0 delivered, 0.35 s) and survives all five collector failure modes with exit 0.
- G setup: import 6 ms, fastest of the nine, 1.3 MB sdk / 2.1 MB deps / 7 dists against ddtrace
  29.5 MB and otel 29 dists. First event 139 ms is init-bound (~112 ms) and is the one column
  behind the field (bugsnag 83). NEXT item 21 is parked: D65 shows relocation does not work.
- H: strelton and sentry are the only two that produce an event at all (url, method, headers and
  query present in both); the other six show 0 under this harness wiring.
- H2: all eight auto-instrumented frameworks give one ValueError with full request context, a
  route template except cherrypy (path only), and no leaked token.

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 21339 | 578007 | 27.1x | 0 |  |
| sentry | 97/97 | 97 | 171765 | 626929 | 3.6x | 0 |  |
| rollbar | 91/97 | 97 | 205474 | 205474 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301057 | 301057 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18660 | 359088 | 19.2x | 0 |  |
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
| strelton | repeat | 0.203 | 0.430 | 0.219 | 4568 | 3 | 0.202-0.204 |
| strelton | unique | 0.125 | 0.244 | 0.134 | 7484 | 3 | 0.125-0.127 |
| sentry | repeat | 1.186 | 2.164 | 1.255 | 797 | 3 | 1.165-1.190 |
| sentry | unique | 0.554 | 0.891 | 0.574 | 1743 | 3 | 0.547-0.563 |
| rollbar | repeat | 49.893 | 55.983 | 49.502 | 20 | 3 | 49.060-49.945 |
| rollbar | unique | 48.007 | 54.998 | 48.093 | 21 | 3 | 48.006-48.008 |
| bugsnag | repeat | 3.145 | 15.343 | 4.226 | 237 | 3 | 3.117-3.165 |
| bugsnag | unique | 3.007 | 15.661 | 4.142 | 241 | 3 | 2.999-3.131 |
| honeybadger | repeat | 1.124 | 1.540 | 1.159 | 863 | 3 | 1.114-1.131 |
| honeybadger | unique | 0.801 | 1.016 | 0.820 | 1220 | 3 | 0.796-0.819 |
| elastic | repeat | 1.613 | 2.803 | 1.618 | 618 | 3 | 1.594-1.616 |
| elastic | unique | 1.283 | 2.531 | 1.296 | 772 | 3 | 1.267-1.359 |
| ddtrace | repeat | 0.401 | 0.626 | 0.411 | 2434 | 3 | 0.398-0.402 |
| ddtrace | unique | 0.164 | 0.270 | 0.170 | 5885 | 3 | 0.160-0.168 |
| otel | repeat | 0.409 | 0.675 | 0.423 | 2366 | 3 | 0.404-0.409 |
| otel | unique | 0.164 | 0.299 | 0.174 | 5735 | 3 | 0.164-0.171 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.28 | none |
| strelton | server_error | 0 | 16 | 0 | 2.76 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.19 | none |
| strelton | garbage | 0 | 1 | 1 | 0.16 | none |
| strelton | closed | 0 | 10 | 0 | 0.45 | none |
| sentry | recover | 0 | 3 | 0 | 0.35 | none |
| sentry | server_error | 0 | 3 | 0 | 0.36 | none |
| sentry | rate_limit | 0 | 1 | 0 | 0.33 | none |
| sentry | garbage | 0 | 1 | 1 | 0.32 | none |
| sentry | closed | 0 | 3 | 0 | 0.31 | none |
| rollbar | recover | 0 | 1 | 0 | 0.35 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.39 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.33 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798111806, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.34 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.34 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.1 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.18 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.45 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.48 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.48 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.46 | none |
| elastic | closed | 0 | 5 | 0 | 1.46 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.35 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:43829/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:37977/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.25 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:40669/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.2 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.19 | none |
| otel | closed | 0 | 8 | 0 | 7.6 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 139 | 157 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 162 | 276 | 312 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 127 | 302 | 335 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 83 | 95 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 47 | 164 | 180 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 88 | 230 | 1464 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 197 | 226 | 250 | 29.5 | 3.6 | 14 | 0 | none |
| otel | 111 | 167 | 191 | 0.5 | 9.4 | 29 | 0 | none |
| newrelic | n/a | n/a | n/a | n/a | n/a | n/a | n/a | skipped |

## H. http request context (flask view raising)

| sdk | events | status | url | method | headers | query | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 1 | 500 | yes | yes | yes | yes | none |
| sentry | 1 | 500 | yes | yes | yes | yes | none |
| rollbar | 0 | 500 | no | no | no | no | none |
| bugsnag | 0 | 500 | no | no | no | no | none |
| honeybadger | 0 | 500 | no | no | no | no | none |
| elastic | 0 | 500 | no | no | no | no | none |
| ddtrace | 0 | 500 | no | no | no | no | none |
| otel | 0 | 500 | no | no | no | no | none |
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

- H measures framework auto-instrumentation as this harness wires it: strelton (own WSGI/ASGI middleware) and sentry (flask integration auto-enabled). rollbar, bugsnag, honeybadger, elastic, ddtrace and otel are driven through their manual/explicit capture API here, so their 0 is a statement about the harness wiring, not about production behaviour with their framework integrations installed.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule (cherrypy dispatches to `default(*args)`). tornado reports the matched rule as regex text, which is the closest it gets.
- B `request` counts events carrying a request object. strelton and sentry report 0% because
  the planted failures in section A are not HTTP requests; both fill the field in H and H2.
  honeybadger's 100% is `payload.get("request") or {}` in its decoder — an empty stub that is
  always truthy, so that column rewards noise rather than context.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn → collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn → exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
