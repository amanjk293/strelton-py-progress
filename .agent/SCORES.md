# Arena scores

generated 2026-12-23 11:49:04 by `python -m benchmarks.arena.run`

pins: certifi 2026.11.20, flask 3.1.0, sentry-sdk 3.1.0, urllib3 2.8.1

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 36347 | 0 |  |
| sentry | 97/97 | 97 | 171784 | 0 |  |

## B. debug value (share of events carrying the field)

| sdk | events | type | stack | source_lines | user | breadcrumbs | release | handled_flag | request |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| sentry | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |

## C. privacy

| sdk | secrets leaked | events with mask | safe text kept |
| --- | --- | --- | --- |
| strelton | none | 10 | 6/6 |
| sentry | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.351 | 0.743 | 0.382 | 2617 | 3 | 0.350-0.353 |
| strelton | unique | 0.234 | 0.428 | 0.246 | 4065 | 3 | 0.230-0.250 |
| sentry | repeat | 1.170 | 2.055 | 1.250 | 800 | 3 | 1.169-1.189 |
| sentry | unique | 0.549 | 0.868 | 0.552 | 1810 | 3 | 0.534-0.557 |

## H. http request context (flask view raising)

| sdk | events | status | url | method | headers | query | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 2 | 500 | yes | yes | yes | yes | none |
| sentry | 1 | 500 | yes | yes | yes | yes | none |

## notes

