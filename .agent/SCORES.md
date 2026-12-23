# Arena scores

generated 2026-12-23 13:19:34 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 34173 | 0 |  |
| sentry | 97/97 | 97 | 171908 | 0 |  |
| rollbar | 87/97 | 97 | 205570 | 0 |  |
| bugsnag | 87/97 | 97 | 609275 | 0 |  |
| honeybadger | 92/97 | 97 | 301539 | 0 |  |
| elastic | 91/97 | 97 | 18600 | 0 |  |
| ddtrace | 92/97 | 97 | 97399 | 0 |  |
| otel | 92/97 | 97 | 110021 | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |

## B. debug value (share of events carrying the field)

| sdk | events | type | stack | source_lines | user | breadcrumbs | release | handled_flag | request |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| sentry | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| rollbar | 97 | 94% | 94% | 0% | 0% | 0% | 0% | 0% | 0% |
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
| strelton | repeat | 0.354 | 1.381 | 0.403 | 2482 | 3 | 0.352-0.368 |
| strelton | unique | 0.236 | 0.496 | 0.253 | 3946 | 3 | 0.235-0.248 |
| sentry | repeat | 1.208 | 2.289 | 1.299 | 770 | 3 | 1.187-1.220 |
| sentry | unique | 0.555 | 0.788 | 0.563 | 1778 | 3 | 0.534-0.570 |
| rollbar | repeat | 49.991 | 56.024 | 49.795 | 20 | 3 | 49.982-49.991 |
| rollbar | unique | 48.031 | 56.968 | 48.472 | 21 | 3 | 48.026-48.937 |
| bugsnag | repeat | 3.265 | 16.199 | 4.501 | 222 | 3 | 3.071-3.287 |
| bugsnag | unique | 3.342 | 19.463 | 4.616 | 217 | 3 | 3.052-3.343 |
| honeybadger | repeat | 1.126 | 1.523 | 1.147 | 872 | 3 | 1.125-1.139 |
| honeybadger | unique | 0.823 | 1.061 | 0.843 | 1186 | 3 | 0.796-0.891 |
| elastic | repeat | 1.604 | 2.906 | 1.611 | 621 | 3 | 1.600-1.611 |
| elastic | unique | 1.363 | 2.455 | 1.335 | 749 | 3 | 1.334-1.481 |
| ddtrace | repeat | 0.409 | 0.652 | 0.416 | 2402 | 3 | 0.407-0.425 |
| ddtrace | unique | 0.159 | 0.242 | 0.167 | 5985 | 3 | 0.158-0.160 |
| otel | repeat | 0.408 | 0.666 | 0.418 | 2390 | 3 | 0.404-0.408 |
| otel | unique | 0.168 | 0.289 | 0.184 | 5445 | 3 | 0.166-0.169 |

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
