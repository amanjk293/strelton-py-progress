# Arena scores

generated 2026-12-23 14:01:48 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 35472 | 0 |  |
| sentry | 97/97 | 97 | 171884 | 0 |  |
| rollbar | 91/97 | 97 | 205569 | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 0 |  |
| honeybadger | 91/97 | 97 | 301648 | 0 |  |
| elastic | 91/97 | 97 | 18642 | 0 |  |
| ddtrace | 91/97 | 97 | 97399 | 0 |  |
| otel | 91/97 | 97 | 110021 | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |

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
| strelton | repeat | 0.370 | 1.473 | 0.423 | 2362 | 3 | 0.349-0.386 |
| strelton | unique | 0.239 | 0.480 | 0.257 | 3892 | 3 | 0.231-0.242 |
| sentry | repeat | 1.180 | 2.210 | 1.244 | 804 | 3 | 1.168-1.185 |
| sentry | unique | 0.562 | 0.768 | 0.569 | 1759 | 3 | 0.558-0.567 |
| rollbar | repeat | 49.949 | 58.004 | 49.633 | 20 | 3 | 49.898-49.977 |
| rollbar | unique | 48.023 | 56.940 | 48.429 | 21 | 3 | 48.016-48.042 |
| bugsnag | repeat | 3.465 | 17.550 | 4.697 | 213 | 3 | 3.022-3.537 |
| bugsnag | unique | 3.055 | 17.434 | 4.280 | 234 | 3 | 3.005-3.283 |
| honeybadger | repeat | 1.147 | 1.572 | 1.195 | 837 | 3 | 1.144-1.159 |
| honeybadger | unique | 0.811 | 1.144 | 0.834 | 1199 | 3 | 0.810-0.962 |
| elastic | repeat | 1.651 | 3.577 | 1.705 | 587 | 3 | 1.641-1.700 |
| elastic | unique | 1.355 | 2.756 | 1.389 | 720 | 3 | 1.309-1.399 |
| ddtrace | repeat | 0.408 | 0.644 | 0.420 | 2384 | 3 | 0.404-0.413 |
| ddtrace | unique | 0.164 | 0.280 | 0.184 | 5446 | 3 | 0.160-0.171 |
| otel | repeat | 0.405 | 0.696 | 0.417 | 2400 | 3 | 0.403-0.413 |
| otel | unique | 0.169 | 0.274 | 0.177 | 5660 | 3 | 0.163-0.169 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.67 | none |
| strelton | server_error | 0 | 17 | 0 | 12.78 | none |
| strelton | rate_limit | 0 | 15 | 0 | 13.63 | none |
| strelton | garbage | 0 | 1 | 1 | 0.46 | none |
| strelton | closed | 0 | 34 | 0 | 12.71 | none |
| sentry | recover | 0 | 3 | 0 | 0.37 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | server_error | 0 | 3 | 0 | 0.38 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | rate_limit | 0 | 1 | 0 | 0.36 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | garbage | 0 | 1 | 1 | 0.36 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| sentry | closed | 0 | 3 | 0 | 0.33 | [sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist |
| rollbar | recover | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.35 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.36 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798034378, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.37 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.35 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.12 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.1 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.19 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.2 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.19 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.19 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.48 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.48 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.52 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.47 | none |
| elastic | closed | 0 | 5 | 0 | 1.47 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.37 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:39079/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.37 | failed to send, dropping 1 traces to intake at http://127.0.0.1:41525/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.27 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:33557/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.21 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.21 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.22 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.2 | none |
| otel | closed | 0 | 8 | 0 | 6.33 | Failed to export spans batch due to timeout, max retries or shutdown. |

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

## notes

- H measures framework auto-instrumentation as this harness wires it: strelton (own WSGI/ASGI middleware) and sentry (flask integration auto-enabled). rollbar, bugsnag, honeybadger, elastic, ddtrace and otel are driven through their manual/explicit capture API here, so their 0 is a statement about the harness wiring, not about production behaviour with their framework integrations installed.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
