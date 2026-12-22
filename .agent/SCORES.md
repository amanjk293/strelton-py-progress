# SCORES

Generated: 2026-12-22T10:12:57Z
Cases: 49 planted failures across 8 apps

| check | strelton | sentry-sdk |
|---|---|---|
| captured | 49/49 | 46/49 |
| type | 49/49 | 42/49 |
| stack | 49/49 | 45/49 |
| source | 49/49 | 45/49 |
| context | 23/23 | 18/23 |
| no_secret | 49/49 | 38/46 |
| mechanism | 2/2 | 0/1 |
| bounded | 1/1 | 0/1 |
| bounded_time | 2/2 | 2/2 |
| bounded_delivery | 2/2 | 2/2 |
| group stable | 3/3 | 3/3 |
| capture call (us, median) | 0.3 | 531.1 |
| peak memory per capture (kB) | 0.4 | 22.7 |
| capture bounded (<= max_capture_ms) | 2/2 | 2/2 |
| delivery bounded (<= max_deliver_ms) | 2/2 | 2/2 |

## Failing cases
### strelton: 0
### sentry: 21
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
- process_child_crash: captured, type, stack, source
- process_unraisable_del: mechanism
- mp_pool_worker: captured, type, stack, source
