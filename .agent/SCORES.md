# Arena scores

generated 2026-12-23 10:46:51 by `python -m benchmarks.arena.run`

pins: certifi 2026.11.20, sentry-sdk 3.1.0, urllib3 2.8.1

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes | exit | error |
| --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 37207 | 0 |  |
| sentry | 97/97 | 97 | 164684 | 0 |  |

## B. debug value (share of events carrying the field)

| sdk | events | type | stack | source_lines | user | breadcrumbs | release | handled_flag | request |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| sentry | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |

## C. privacy

| sdk | secrets leaked | events with mask | safe text kept |
| --- | --- | --- | --- |
| strelton | private_key | 9 | 6/6 |
| sentry | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |

## E. performance (in-process capture)

| sdk | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | 0.339 | 17.283 | 1.104 | 906 | 3 | 0.339-0.343 |
| sentry | 1.075 | 2.194 | 1.144 | 874 | 3 | 1.069-1.081 |

## notes

- sentry: stderr tail `[sentry] Sentry will get errors from this app but not the request trace around them, and none of its logs. The checklist shows what to change. If you're setting up Sentry, it is strongly recommended t`
