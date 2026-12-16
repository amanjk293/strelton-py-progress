# Migrate from Rollbar

Replace `rollbar.report_exc_info()` with `strelton.capture_exception()` and
`rollbar.report_message()` with `strelton.capture_message()`. Replace
`rollbar.init(...)` with `strelton.init(dsn=...)`.
