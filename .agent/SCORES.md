# SCORES

Generated: 2026-12-22T05:58:58Z
Cases: 35 planted failures across 5 apps

| check | strelton | sentry-sdk |
|---|---|---|
| captured | 35/35 | 35/35 |
| type | 35/35 | 33/35 |
| stack | 35/35 | 35/35 |
| source | 35/35 | 35/35 |
| context | 23/23 | 18/23 |
| no_secret | 35/35 | 28/35 |
| group stable | 3/3 | 3/3 |
| capture call (us, median) | 0.3 | 523.4 |
| peak memory per capture (kB) | 0.4 | 15.7 |

## Failing cases
### strelton: 0
### sentry: 13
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
