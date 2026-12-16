# Migrate from New Relic

Remove the New Relic agent wrapper and call `strelton.init(dsn=...)`. Replace
`newrelic.agent.record_exception()` with `strelton.capture_exception()`.
`strelton doctor` reports conflicting APM libraries.
