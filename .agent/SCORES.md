# Arena scores

generated 2026-12-23 10:57:36 by `python -m benchmarks.arena.run`

pins: certifi 2026.11.20, sentry-sdk 3.1.0, urllib3 2.8.1

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 34394 | 0 |  |
| sentry | 97/97 | 97 | 165009 | 0 |  |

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

| sdk | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | 0.333 | 16.827 | 1.000 | 1000 | 3 | 0.329-0.334 |
| sentry | 1.078 | 2.045 | 1.136 | 880 | 3 | 1.071-1.084 |

## notes

- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
