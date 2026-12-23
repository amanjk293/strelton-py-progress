# Arena scores

generated 2026-12-23 13:37:56 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 36276 | 0 |  |
| sentry | 97/97 | 97 | 171801 | 0 |  |
| rollbar | 86/97 | 97 | 205576 | 0 |  |
| bugsnag | 86/97 | 97 | 609275 | 0 |  |
| honeybadger | 91/97 | 97 | 300291 | 0 |  |
| elastic | 91/97 | 97 | 18640 | 0 |  |
| ddtrace | 91/97 | 97 | 97399 | 0 |  |
| otel | 91/97 | 97 | 110021 | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |

## A2. coverage by category (captured/planted)

| sdk | async | background_job | chained | database | grouped | http | logging | privacy | privacy_safe | thread | timeout | unhandled | warning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| sentry | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| rollbar | 4/4 | 4/4 | 1/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| bugsnag | 4/4 | 4/4 | 1/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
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
| strelton | repeat | 0.350 | 1.337 | 0.385 | 2597 | 3 | 0.347-0.352 |
| strelton | unique | 0.236 | 0.500 | 0.258 | 3881 | 3 | 0.234-0.246 |
| sentry | repeat | 1.182 | 2.164 | 1.253 | 798 | 3 | 1.175-1.192 |
| sentry | unique | 0.567 | 0.804 | 0.576 | 1735 | 3 | 0.565-0.568 |
| rollbar | repeat | 49.999 | 57.936 | 50.023 | 20 | 3 | 49.987-49.999 |
| rollbar | unique | 48.060 | 55.113 | 48.496 | 21 | 3 | 48.040-48.916 |
| bugsnag | repeat | 3.197 | 18.819 | 4.467 | 224 | 3 | 3.142-3.459 |
| bugsnag | unique | 3.443 | 21.078 | 4.787 | 209 | 3 | 3.070-3.452 |
| honeybadger | repeat | 1.133 | 1.557 | 1.169 | 855 | 3 | 1.129-1.357 |
| honeybadger | unique | 0.811 | 1.080 | 0.834 | 1199 | 3 | 0.802-0.822 |
| elastic | repeat | 1.626 | 3.766 | 1.656 | 604 | 3 | 1.617-1.691 |
| elastic | unique | 1.299 | 2.308 | 1.305 | 766 | 3 | 1.289-1.333 |
| ddtrace | repeat | 0.403 | 0.632 | 0.414 | 2416 | 3 | 0.401-0.404 |
| ddtrace | unique | 0.166 | 0.266 | 0.173 | 5780 | 3 | 0.164-0.167 |
| otel | repeat | 0.406 | 0.655 | 0.426 | 2350 | 3 | 0.402-0.411 |
| otel | unique | 0.167 | 0.280 | 0.180 | 5549 | 3 | 0.160-0.167 |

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
