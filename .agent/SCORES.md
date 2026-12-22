# SCORES

Generated: 2026-12-22T08:03:27Z (this tree, with the celery state fix; the concurrent run's 08:45Z copy came from the same base without it)
Cases: 43 planted failures across 6 apps

| check | strelton | sentry-sdk |
|---|---|---|
| captured | 43/43 | 42/43 |
| type | 43/43 | 38/43 |
| stack | 43/43 | 41/43 |
| source | 43/43 | 41/43 |
| context | 23/23 | 18/23 |
| no_secret | 43/43 | 34/42 |
| bounded | 1/1 | 0/1 |
| bounded_time | 2/2 | 2/2 |
| bounded_delivery | 2/2 | 2/2 |
| group stable | 3/3 | 3/3 |
| capture call (us, median) | 0.3 | 512.9 |
| peak memory per capture (kB) | 0.4 | 19.3 |
| capture bounded (<= max_capture_ms) | 2/2 | 2/2 |
| delivery bounded (<= max_deliver_ms) | 2/2 | 2/2 |

## Failing cases
### strelton: 0
### sentry: 18
- plain_value_error: no_secret
- plain_custom_error: type
- plain_chain: type
- flask_secret: no_secret
- flask_query: no_secret
- flask_header: no_secret
- fastapi_secret: no_secret
- django_value: context
- django_key: context
- django_secret: context, no_secret
- django_zero: context
- django_nested: context
- celery_secret: no_secret
- stress_chain: type
- stress_group: type, stack, source
- stress_asyncio: captured, type, stack, source
- stress_huge_message: bounded
- stress_locals: no_secret
