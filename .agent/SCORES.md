# Arena scores

generated 2026-12-23 11:31:13 by `python -m benchmarks.arena.run`

pins: certifi 2026.11.20, sentry-sdk 3.1.0, urllib3 2.8.1

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 35567 | 0 |  |
| sentry | 97/97 | 97 | 164832 | 0 |  |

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
| strelton | repeat | 0.354 | 2.291 | 0.438 | 2285 | 3 | 0.352-0.360 |
| strelton | unique | 0.242 | 1.389 | 0.279 | 3582 | 3 | 0.239-0.249 |
| sentry | repeat | 1.168 | 2.260 | 1.247 | 802 | 3 | 1.155-1.204 |
| sentry | unique | 0.541 | 0.874 | 0.565 | 1769 | 3 | 0.536-0.546 |

## notes

- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
