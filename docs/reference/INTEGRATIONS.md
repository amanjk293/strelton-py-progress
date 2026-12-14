# Integration index

Generated from `strelton/integrations` by `tools/gen_reference.py`.

| Module | Exported names |
|---|---|
| `strelton.integrations.apscheduler` | `APSchedulerIntegration`, `APSchedulerNotInstalledError`, `_get_crontab`, `_get_interval_schedule`, `_get_monitor_config`, `_get_timezone_name` |
| `strelton.integrations.celery_integration` | `CeleryError`, `CeleryInstrumentation`, `CeleryTaskState`, `instrument_celery`, `instrument_celery_task` |
| `strelton.integrations.data_apps` | `dash_app`, `gradio_app`, `instrument_data_app`, `nicegui_app`, `panel_app`, `reflex_app`, `shiny_app`, `streamlit_app` |
| `strelton.integrations.db` | `AsyncConnectionProxy`, `ConnectionProxy`, `CursorProxy`, `DBSpan`, `db_span`, `django_execute_wrapper`, `emit_db_span`, `instrument_async_redis`, `instrument_asyncpg`, `instrument_cassandra`, `instrument_clickhouse`, `instrument_cockroach`, `instrument_connection`, `instrument_couchbase`, `instrument_dbapi`, `instrument_dbapi_module`, `instrument_duckdb`, `instrument_elasticsearch`, `instrument_mariadb`, `instrument_mysql`, `instrument_neo4j`, `instrument_opensearch`, `instrument_oracledb`, `instrument_psycopg`, `instrument_pymongo`, `instrument_pymysql`, `instrument_redis`, `instrument_snowflake`, `instrument_sqlalchemy`, `instrument_sqlite3`, `instrument_sqlite3_module`, `instrument_tidb`, `sanitize_statement`, `statement_fingerprint` |
| `strelton.integrations.feature_flags` | `FeatureContext`, `FeatureFlag`, `FeatureFlagClient`, `FeatureFlagError`, `FlagEvaluation`, `ProviderFlagAdapter`, `RemoteFlagProvider`, `record_flag_change` |
| `strelton.integrations.frameworks` | `ASGI_FRAMEWORKS`, `CORE_ASGI_FRAMEWORKS`, `CORE_FRAMEWORKS`, `CORE_WSGI_FRAMEWORKS`, `NATIVE_FRAMEWORKS`, `SUPPORTED_FRAMEWORKS`, `WSGI_FRAMEWORKS`, `aiohttp_middleware`, `blacksheep_instrument`, `bottle_instrument`, `cherrypy_instrument`, `detect_framework`, `django_instrument`, `falcon_instrument`, `fastapi_instrument`, `flask_instrument`, `hug_instrument`, `instrument_framework`, `litestar_instrument`, `pyramid_instrument`, `quart_instrument`, `reflex_instrument`, `robyn_instrument`, `sanic_instrument`, `sanic_middleware`, `starlette_instrument`, `tornado_middleware` |
| `strelton.integrations.graphql` | `GraphQLField`, `GraphQLOperation`, `current_operation`, `graphql_operation`, `instrument_graphql_execute`, `instrument_resolver`, `operation_name`, `operation_type` |
| `strelton.integrations.grpc` | `GrpcClientInterceptor`, `GrpcServerInterceptor` |
| `strelton.integrations.gui` | `GuiExceptionHooks`, `GuiFramework`, `detect_gui_framework`, `install_gui_hooks` |
| `strelton.integrations.mcp` | `MCPServerInstrumentation`, `instrument_mcp_call`, `instrument_mcp_client` |
| `strelton.integrations.messaging_auto` | `install_messaging_instrumentation` |
| `strelton.integrations.orchestration` | `Freshness`, `airflow_task`, `dagster_op`, `dataset_counts`, `dbt_model`, `freshness`, `instrument_orchestrator`, `kedro_node`, `luigi_task`, `prefect_task`, `snakemake_rule` |
| `strelton.integrations.orchestration_auto` | `install_orchestration_instrumentation` |
| `strelton.integrations.otel_bridge` | `OTLPHTTPExporter`, `OTelBridge`, `OTelError`, `export_to_otel`, `otlp_logs_payload`, `otlp_metrics_payload`, `otlp_traces_payload`, `to_otel_log`, `to_otel_metric`, `to_otel_span` |
| `strelton.integrations.plotting` | `MatplotlibInstrumentation`, `MatplotlibNotInstalledError`, `instrument_matplotlib` |
| `strelton.integrations.queues` | `ConsumeContext`, `QueueEnvelope`, `consume_span`, `extract_headers`, `inject_headers`, `instrument_aio_pika`, `instrument_arq`, `instrument_dramatiq`, `instrument_huey`, `instrument_kafka_producer`, `instrument_pika`, `instrument_rq`, `publish_span` |
| `strelton.integrations.registry` | `INTEGRATIONS`, `Integration`, `detect_active_integrations`, `integration_health`, `integration_status`, `missing_extras` |
| `strelton.integrations.schedulers` | `SchedulerPolicy`, `SchedulerRunner`, `SchedulerTimeoutError`, `instrument_apscheduler`, `instrument_celery_beat`, `instrument_django_command`, `instrument_schedule` |
| `strelton.integrations.scrapy_integration` | `ScrapyMiddleware`, `instrument_scrapy_callback` |
| `strelton.integrations.serverless` | `azure_function_handler`, `flush_azure`, `flush_lambda`, `is_azure_function`, `is_lambda`, `lambda_handler` |
| `strelton.integrations.web` | `ASGIMiddleware`, `WSGIMiddleware`, `asgi_middleware`, `capture_background`, `wsgi_middleware` |
