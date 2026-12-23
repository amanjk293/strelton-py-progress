# BACKLOG.md

- Sampling + rate limiting with deterministic per-issue sampling.
- `before_breadcrumb` hook (before_send exists).
- Attach local variables opt-in (`with_vars=True`) with deeper scrubbing.
- Stack trace: `in_app` include/exclude globs; native frame annotations.
- Transport: gzip envelope, batching, background thread with bounded queue.
- Grouping: user-overridable `fingerprint` rules; stack-hash option.
- Logging integration: dedupe + `exc_info` handling parity tests.
- Celery: distinguish `task_failure` vs `task_retry`.
- Django: `got_request_exception` + request breadcrumbs.
