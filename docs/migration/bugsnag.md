# Migrate from Bugsnag

Replace `bugsnag.notify(exc)` with `strelton.capture_exception(exc)` and
`bugsnag.leave_breadcrumb(...)` with `strelton.add_breadcrumb(...)`. Initialise
once with `strelton.init(dsn=...)`. The Sentry codemod is a useful starting
point for repositories that wrap Bugsnag behind an internal helper.
