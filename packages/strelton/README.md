# Strelton

**Pure-Python observability SDK for applications, jobs and AI/ML workloads.**

[![PyPI](https://img.shields.io/pypi/v/strelton.svg)](https://pypi.org/project/strelton/)
[![Python](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14%20%7C%203.15-blue.svg)](https://pypi.org/project/strelton/)
[![Typed](https://img.shields.io/badge/typing-py.typed-blue.svg)](https://peps.python.org/pep-0561/)

Strelton collects errors, logs, traces, metrics, jobs, sessions, replays and
AI/ML telemetry behind one typed API. The core has no runtime dependencies;
integrations are optional and load only when enabled.

## Install

```bash
python -m pip install --upgrade strelton
python -m pip install "strelton[all]"   # optional integrations
```

## Quick start

```python
import strelton

events = []
strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    dry_run=True,
    mode="inline",
    handler=events.append,
)
try:
    1 / 0
except ZeroDivisionError:
    strelton.capture_exception()
strelton.capture_message("hello")
strelton.close()
```

## Delivery

- No `queue_dir`: best effort.
- `queue_dir` set: at-least-once disk spooling.
- `queue_dir` + `spool_fsync=True`: durable across process and OS crashes.
- Multi-worker servers: set `spool_per_pid=True` (or
  `STRELTON_SPOOL_PER_PID=1`) so each worker locks its own spool.
- Delivery can replay after a crash; deduplicate by `event_id`.

## Tracing

- W3C `traceparent`/`tracestate`, B3 and baggage propagation.
- `start_transaction(trace_context=...)` joins incoming traces.
- `capture_trace_context()` carries a trace across threads or queues.
- OpenTelemetry span contexts convert with `trace_context_from_otel()`.

## Documentation

- [Integration support and test evidence](CLAIMS.md)
- [API reference](docs/reference/API.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [License](LICENSE)

Python 3.9–3.15, including free-threaded builds. `py.typed` is included.
