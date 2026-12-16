# Migrate from Datadog

Remove `ddtrace.patch_all()` and call `strelton.init(dsn=...)`. Strelton's
zero-code hooks instrument HTTP clients, Django, Flask, FastAPI, Starlette,
Celery and SQLAlchemy. Keep Datadog for metrics if needed; the two SDKs can
run side by side.
