# Strelton

A Python error-monitoring SDK, built to be measured honestly against `sentry-sdk`.

## Quick start

```python
import strelton

strelton.init(transport=strelton.MemoryTransport(), environment="dev", release="1.0")
strelton.set_user({"id": 42})
try:
    risky()
except Exception:
    strelton.capture_exception()          # handled=True by default
```

Unhandled escapes are captured with `handled=False` automatically via frameworks
(Flask/FastAPI/Django) and via the installed `sys.excepthook`.

## Integrations

```python
strelton.integrations.init_flask(app)       # Flask
strelton.integrations.init_fastapi(app)     # FastAPI / Starlette
# Django: add "strelton.integrations.django.StreltonMiddleware" to MIDDLEWARE
strelton.integrations.init_celery(app)      # Celery
strelton.integrations.init_logging(level=logging.ERROR)
```

## Design notes

- Real function names, never `[Filtered]`.
- Correct `mechanism.handled` flags (escaped = False).
- Source lines + pre/post context on by default.
- Request fields are deduplicated.
- Aggressive client-side secret scrubbing (messages, user, headers, tags, extra,
  exception text, and known token literals in source context).

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
python -m pytest -q
python scorecard/run_scorecard.py
```
