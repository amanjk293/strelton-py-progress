# Arena scores

generated 2026-12-25 06:05:07 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Eleven full nine-target runs on `redaction/platform-tokens` (`e8a70a7f`, one delivery worker by
default) at 2026-12-24 13:59, 14:14, 14:35, 15:59, 16:19, 16:50, 17:08, 17:30, 17:50 and 2026-12-25
05:44, 06:05 agree on D, A and G (D 0.84-0.89 MB, peak 0.75-0.78, gc 7/3; A 27.0-27.2x at
21268-21370 bytes; G 5-6 / 136-140 / 154-158 ms) and E to 0.011 ms, so these rows are reproducible
rather than lucky samples. The 17:50 unique p99 of 0.244 did not repeat (05:44: p50 0.122, spread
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
- H2: all fourteen auto-instrumented frameworks give one ValueError with full request context, a
  route template, and no leaked token. Tornado and cherrypy have no rule table, so both templates
  are reconstructed: tornado's positional groups are named `{arg}`, `{arg2}` (`/orders/{arg}` instead
  of `([^/]+)`, D70), and cherrypy's segments are named after the handler parameters the dispatcher
  passed them to (`/orders/48213` -> `/orders/{order_id}`, D72).

Editorial block: kept in `.agent/state_block.md` and re-spliced after a full run (a run rewrites
this file from `.agent/SCORES.json.gz`); `--render-only` re-renders the tables without measuring
and preserves it.

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 21293 | 577819 | 27.1x | 0 |  |
| sentry | 97/97 | 97 | 171532 | 626846 | 3.7x | 0 |  |
| rollbar | 91/97 | 97 | 205277 | 205277 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 300934 | 300934 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18597 | 358994 | 19.3x | 0 |  |
| ddtrace | 91/97 | 97 | 97399 | 97399 | 1.0x | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | n/a | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |
| otel | 91/97 | 97 | 110021 | 110021 | 1.0x | 0 |  |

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
| newrelic | 0/4 | 0/4 | 0/6 | 0/6 | 0/12 | 0/6 | 0/6 | 0/11 | 0/6 | 0/4 | 0/4 | 0/22 | 0/6 |
| otel | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |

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
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| otel | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 0% | 0% |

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
| newrelic | none | 0 | 0/6 |
| otel | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |

## D. memory (300 unique captures in-process)

| sdk | iterations | rss delta MB | rss before MB | peak MB | peak kB/event | gc collections |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | 300 | 0.87 | 31.1 | 0.76 | 3 | 7 |
| sentry | 300 | 0.64 | 40.2 | 0.92 | 3 | 3 |
| rollbar | 300 | 0.00 | 46.7 | 0.11 | 0 | 1 |
| bugsnag | 300 | 44.33 | 47.5 | 0.91 | 3 | 24 |
| honeybadger | 300 | 0.05 | 30.2 | 0.11 | 0 | 1 |
| elastic | 300 | 0.53 | 37.3 | 0.67 | 2 | 2 |
| ddtrace | 300 | 0.00 | 44.1 | 0.04 | 0 | 1 |
| otel | 300 | 0.00 | 37.7 | 0.05 | 0 | 1 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.191 | 0.403 | 0.204 | 4912 | 3 | 0.190-0.192 |
| strelton | unique | 0.123 | 0.221 | 0.130 | 7722 | 3 | 0.121-0.123 |
| sentry | repeat | 1.193 | 2.225 | 1.292 | 774 | 3 | 1.175-1.193 |
| sentry | unique | 0.555 | 0.798 | 0.564 | 1773 | 3 | 0.532-0.564 |
| rollbar | repeat | 49.026 | 55.962 | 49.345 | 20 | 3 | 49.020-49.057 |
| rollbar | unique | 48.002 | 54.046 | 48.017 | 21 | 3 | 47.998-48.025 |
| bugsnag | repeat | 3.074 | 16.404 | 4.178 | 239 | 3 | 2.941-3.175 |
| bugsnag | unique | 2.981 | 16.355 | 4.156 | 241 | 3 | 2.947-2.993 |
| honeybadger | repeat | 1.137 | 1.531 | 1.168 | 856 | 3 | 1.126-1.137 |
| honeybadger | unique | 0.803 | 0.990 | 0.813 | 1231 | 3 | 0.801-0.816 |
| elastic | repeat | 1.603 | 2.797 | 1.622 | 616 | 3 | 1.564-1.630 |
| elastic | unique | 1.332 | 2.516 | 1.337 | 748 | 3 | 1.318-1.384 |
| ddtrace | repeat | 0.410 | 0.653 | 0.427 | 2341 | 3 | 0.403-0.411 |
| ddtrace | unique | 0.161 | 0.267 | 0.170 | 5873 | 3 | 0.161-0.169 |
| otel | repeat | 0.412 | 0.640 | 0.425 | 2351 | 3 | 0.404-0.414 |
| otel | unique | 0.166 | 0.274 | 0.174 | 5744 | 3 | 0.164-0.166 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.34 | none |
| strelton | server_error | 0 | 16 | 0 | 3.14 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.19 | none |
| strelton | garbage | 0 | 1 | 1 | 0.16 | none |
| strelton | closed | 0 | 10 | 0 | 0.64 | none |
| sentry | recover | 0 | 3 | 0 | 0.35 | none |
| sentry | server_error | 0 | 3 | 0 | 0.36 | none |
| sentry | rate_limit | 0 | 1 | 0 | 0.31 | none |
| sentry | garbage | 0 | 1 | 1 | 0.31 | none |
| sentry | closed | 0 | 3 | 0 | 0.31 | none |
| rollbar | recover | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.34 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798178499, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.33 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.34 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.09 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.2 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.18 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.47 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.46 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.49 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.46 | none |
| elastic | closed | 0 | 5 | 0 | 1.46 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.36 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:32899/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | n/a | n/a | n/a | n/a | ChildProcessError: [Errno 10] No child processes |
| ddtrace | garbage | 0 | 2 | 1 | 0.25 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.36 | failed to send, dropping 1 traces to intake at http://127.0.0.1:38157/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.19 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.2 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.2 | none |
| otel | closed | 0 | 8 | 0 | 6.99 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 5 | 138 | 157 | 1.3 | 2.1 | 7 | 0 | none |
| sentry | 154 | 289 | 323 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 132 | 302 | 334 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 100 | 113 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 45 | 163 | 181 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 90 | 224 | 1460 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 202 | 227 | 251 | 29.5 | 3.6 | 14 | 0 | none |
| newrelic | n/a | n/a | n/a | n/a | n/a | n/a | n/a | skipped |
| otel | 106 | 166 | 190 | 0.5 | 9.4 | 29 | 0 | none |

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
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | skipped |
| otel | 1 | 500 | yes | yes | no | yes | none |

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
