# Arena scores

generated 2026-12-23 12:09:20 by `python -m benchmarks.arena.run`

pins: certifi 2026.11.20, flask 3.1.0, sentry-sdk 3.1.0, urllib3 2.8.1

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 34227 | 0 |  |
| sentry | 97/97 | 97 | 171908 | 0 |  |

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
| strelton | repeat | 0.344 | 0.726 | 0.365 | 2742 | 3 | 0.341-0.359 |
| strelton | unique | 0.235 | 0.451 | 0.246 | 4065 | 3 | 0.232-0.238 |
| sentry | repeat | 1.213 | 2.377 | 1.326 | 754 | 3 | 1.198-1.224 |
| sentry | unique | 0.557 | 0.846 | 0.584 | 1712 | 3 | 0.533-0.561 |

## H. http request context (flask view raising)

| sdk | events | status | url | method | headers | query | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 1 | 500 | yes | yes | yes | yes | none |
| sentry | 1 | 500 | yes | yes | yes | yes | none |

## notes

