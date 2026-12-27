# Configuration reference

Generated from `strelton.Config` by `tools/gen_reference.py`.

The Keyword column is what to pass to `strelton.init()`: the field name is not always the keyword (`process_model` is `mode`, `tracing_enabled` is `tracing`), and a field marked environment only is read from its variable, never from a keyword.

| Field | Type | Default | Environment | Keyword | Meaning |
|---|---|---|---|---|---|
| `enabled` | `bool` | `True` | `STRELTON_ENABLED` | `enabled` | Enable or disable the SDK |
| `debug` | `bool` | `False` | `STRELTON_DEBUG` | `debug` | Emit SDK debug logs |
| `dry_run` | `bool` | `False` | `STRELTON_DRY_RUN` | `dry_run` | Inspect without network delivery |
| `sample_rate` | `float` | `1.0` | `STRELTON_SAMPLE_RATE` | `sample_rate` | Error and message sample rate |
| `environment` | `str` | `'production'` | `STRELTON_ENVIRONMENT` | `environment` | Deployment environment |
| `release` | `str` | `''` | `STRELTON_RELEASE` | `release` | Release identifier |
| `environment_source` | `str` | `''` | derived | environment only | Detected source of the environment |
| `release_source` | `str` | `''` | derived | environment only | Detected source of the release |
| `region` | `str` | `''` | `STRELTON_REGION` | `region` | Data region |
| `service` | `str` | `''` | `STRELTON_SERVICE` | `service` | Service name |
| `log_level` | `str` | `'INFO'` | `STRELTON_LOG_LEVEL` | `log_level` | SDK log level |
| `process_model` | `str` | `'auto'` | `STRELTON_PROCESS_MODEL` | `mode` | Delivery process model: `auto`, `thread`, `inline` or `at_exit` (`atexit` is an alias) |
| `queue_dir` | `str` | `''` | `STRELTON_QUEUE_DIR` or `STRELTON_SPOOL` | `queue_dir` | Disk queue directory |
| `spool_per_pid` | `bool` | `False` | `STRELTON_SPOOL_PER_PID` | `spool_per_pid` | Give each process its own subdirectory under `queue_dir` |
| `importtime_path` | `str` | `''` | `STRELTON_IMPORTTIME_PATH` | environment only | Import-time report path |
| `host_agent_socket` | `str` | `''` | `STRELTON_HOST_AGENT_SOCKET` | environment only | Host agent socket path |
| `tunnel` | `str` | `''` | `STRELTON_TUNNEL` | environment only | Relay tunnel identifier |
| `profiling` | `bool` | `False` | `STRELTON_PROFILING` | `profiling` | Enable profiling |
| `perf` | `str` | `'off'` | `STRELTON_PERF` | environment only | Performance mode |
| `init` | `str` | `'manual'` | `STRELTON_INIT` | `init` | Initialisation mode |
| `tracing_enabled` | `bool` | `False` | `STRELTON_TRACING` or `STRELTON_TRACING_ENABLED` | `tracing` | Enable tracing |
| `traces_sample_rate` | `float` | `0.1` | `STRELTON_TRACES_SAMPLE_RATE` | `traces_sample_rate` | Trace sample rate |
| `redaction_enabled` | `bool` | `True` | `STRELTON_REDACTION_ENABLED` | `redaction_enabled` | Enable built-in recursive redaction |
| `redaction_keys_add` | `tuple[str, ...]` | `()` | `STRELTON_REDACTION_KEYS_ADD` | `redaction_keys_add` | Additional redaction keys |
| `redaction_patterns_add` | `tuple[str, ...]` | `()` | `STRELTON_REDACTION_PATTERNS_ADD` | `redaction_patterns_add` | Additional redaction patterns |
| `redaction_entropy` | `bool` | `True` | `STRELTON_REDACTION_ENTROPY` | `redaction_entropy` | Enable entropy redaction |
| `redaction_ip` | `str` | `'truncate'` | `STRELTON_REDACTION_IP` | `redaction_ip` | IP address policy |
| `consent_default` | `tuple[str, ...]` | `()` | `STRELTON_CONSENT_DEFAULT` | `consent_default` | Default consent categories |
| `ignore_errors` | `tuple[str, ...]` | `()` | `STRELTON_IGNORE_ERRORS` | `ignore_errors` | Error types to ignore |
| `control_flow` | `str` | `'drop'` | `STRELTON_CONTROL_FLOW` | `control_flow` | Control-flow exception policy |
| `dedupe_window` | `float` | `0.0` | `STRELTON_DEDUPE_WINDOW` | `dedupe_window` | Suppression window in seconds; `0.0` sends every capture, like the other SDKs measured in `docs/benchmarks/dedupe-defaults.json` |
| `dedupe_max_entries` | `int` | `1000` | `STRELTON_DEDUPE_MAX_ENTRIES` | `dedupe_max_entries` | Maximum deduplication entries |
| `breadcrumbs_logging` | `bool` | `True` | `STRELTON_BREADCRUMBS_LOGGING` | `breadcrumbs_logging` | Capture logging breadcrumbs |
| `breadcrumbs_http` | `bool` | `True` | `STRELTON_BREADCRUMBS_HTTP` | `breadcrumbs_http` | Capture HTTP breadcrumbs |
| `breadcrumbs_db` | `bool` | `True` | `STRELTON_BREADCRUMBS_DB` | `breadcrumbs_db` | Capture database breadcrumbs |
| `request_events` | `bool` | `False` | `STRELTON_REQUEST_EVENTS` | `request_events` |  |
| `max_breadcrumbs` | `int` | `100` | `STRELTON_MAX_BREADCRUMBS` | `max_breadcrumbs` | Maximum stored breadcrumbs |
| `connection` | `Optional[Connection]` | `None` | `STRELTON_DSN` or `STRELTON_KEY` | `dsn` | Parsed DSN connection |
