from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from typing import Any, Callable


class Adapter:
    name = "base"
    supports_manual_capture = True
    supports_breadcrumbs = True
    supports_user = True
    supports_tags = True

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        raise NotImplementedError

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        raise NotImplementedError

    def capture_message(self, message: str, level: str) -> Any:
        return None

    def breadcrumb(self, message: str, category: str, data: dict[str, Any]) -> None:
        return None

    def set_user(self, user: dict[str, Any]) -> None:
        return None

    def set_tag(self, key: str, value: str) -> None:
        return None

    def set_context(self, name: str, value: dict[str, Any]) -> None:
        return None

    def flush(self, timeout: float = 10.0) -> None:
        return None

    def instrument_app(self, app: Any) -> None:
        return None


@dataclass
class _StreltonAdapter(Adapter):
    name = "strelton"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        import strelton

        strelton.init(
            dsn=dsn,
            release=options.get("release"),
            environment=options.get("environment", "arena"),
            send_default_pii=False,
            dedupe_window=float(options.get("dedupe_window") or 0.0),
            mode=options.get("mode") or None,
        )

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        import strelton

        return strelton.capture_exception(exc)

    def capture_message(self, message: str, level: str) -> Any:
        import strelton

        return strelton.capture_message(message, level)

    def breadcrumb(self, message: str, category: str, data: dict[str, Any]) -> None:
        import strelton

        strelton.add_breadcrumb(message=message, category=category, data=data)

    def set_user(self, user: dict[str, Any]) -> None:
        import strelton

        strelton.set_user(user)

    def set_tag(self, key: str, value: str) -> None:
        import strelton

        strelton.set_tag(key, value)

    def set_context(self, name: str, value: dict[str, Any]) -> None:
        import strelton

        strelton.set_context(name, value)

    def flush(self, timeout: float = 10.0) -> None:
        import strelton

        strelton.flush(timeout=timeout)


@dataclass
class _SentryAdapter(Adapter):
    name = "sentry"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        import sentry_sdk

        kwargs: dict[str, Any] = {
            "dsn": dsn,
            "release": options.get("release"),
            "environment": options.get("environment", "arena"),
            "traces_sample_rate": 0.0,
            "default_integrations": True,
        }
        if "data_collection" in _sentry_options():
            kwargs["data_collection"] = {"user_info": False, "http_bodies": []}
        else:
            kwargs["send_default_pii"] = False
        sentry_sdk.init(**kwargs)

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        import sentry_sdk

        return sentry_sdk.capture_exception(exc)

    def capture_message(self, message: str, level: str) -> Any:
        import sentry_sdk

        return sentry_sdk.capture_message(message, level)

    def breadcrumb(self, message: str, category: str, data: dict[str, Any]) -> None:
        import sentry_sdk

        sentry_sdk.add_breadcrumb(message=message, category=category, data=data)

    def set_user(self, user: dict[str, Any]) -> None:
        import sentry_sdk

        sentry_sdk.set_user(user)

    def set_tag(self, key: str, value: str) -> None:
        import sentry_sdk

        sentry_sdk.set_tag(key, value)

    def set_context(self, name: str, value: dict[str, Any]) -> None:
        import sentry_sdk

        sentry_sdk.set_context(name, value)

    def flush(self, timeout: float = 10.0) -> None:
        import sentry_sdk

        sentry_sdk.flush(timeout=timeout)


@dataclass
class _RollbarAdapter(Adapter):
    name = "rollbar"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        import rollbar

        self._rollbar = rollbar
        self._endpoint = endpoint
        host, port, _ = _split_endpoint(endpoint)
        rollbar.init(
            "arena_rollbar_token",
            options.get("environment", "arena"),
            handler="blocking",
            endpoint=f"http://{host}:{port}/api/1/",
            capture_ip=False,
            allow_logging_basic_config=False,
        )

    def instrument_app(self, app: Any) -> None:
        from rollbar.contrib.flask import init

        host, port, _ = _split_endpoint(self._endpoint)
        init(
            app,
            "arena_rollbar_token",
            environment="arena",
            handler="blocking",
            endpoint=f"http://{host}:{port}/api/1/",
            capture_ip=False,
            allow_logging_basic_config=False,
        )

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        return self._rollbar.report_exc_info((type(exc), exc, exc.__traceback__))

    def capture_message(self, message: str, level: str) -> Any:
        return self._rollbar.report_message(message, level)

    def flush(self, timeout: float = 10.0) -> None:
        return None


@dataclass
class _BugsnagAdapter(Adapter):
    name = "bugsnag"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        import bugsnag

        self._bugsnag = bugsnag
        bugsnag.configure(
            api_key="0123456789abcdef0123456789abcdef",
            release_stage=options.get("environment", "arena"),
            endpoint=endpoint + "/notify",
            session_endpoint=endpoint + "/sessions",
            auto_notify=True,
            send_code=False,
            project_root=os.getcwd(),
        )

    def instrument_app(self, app: Any) -> None:
        import bugsnag.flask

        bugsnag.flask.handle_exceptions(app)

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        return self._bugsnag.notify(exc)

    def capture_message(self, message: str, level: str) -> Any:
        return self._bugsnag.notify(RuntimeError(message))

    def flush(self, timeout: float = 10.0) -> None:
        from bugsnag.legacy import default_client

        default_client.flush(int(timeout * 1000))


@dataclass
class _HoneybadgerAdapter(Adapter):
    name = "honeybadger"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        from honeybadger import honeybadger

        self._honeybadger = honeybadger
        self._options = dict(options)
        self._endpoint = endpoint
        kwargs: dict[str, Any] = {
            "api_key": "hbp_arenaapikey1234567890",
            "environment": options.get("environment", "arena"),
            "force_sync": True,
            "params_filters": ["password", "token"],
        }
        if endpoint:
            kwargs["endpoint"] = endpoint
        honeybadger.configure(**kwargs)

    def instrument_app(self, app: Any) -> None:
        from honeybadger.contrib.flask import FlaskHoneybadger

        app.config["HONEYBADGER_API_KEY"] = "hbp_arenaapikey1234567890"
        app.config["HONEYBADGER_ENVIRONMENT"] = self._options.get(
            "environment", "arena"
        )
        app.config["HONEYBADGER_FORCE_SYNC"] = True
        app.config["HONEYBADGER_PARAMS_FILTERS"] = ["password", "token"]
        if self._endpoint:
            app.config["HONEYBADGER_ENDPOINT"] = self._endpoint
        FlaskHoneybadger(app, report_exceptions=True)

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        return self._honeybadger.notify(exc)

    def capture_message(self, message: str, level: str) -> Any:
        return self._honeybadger.notify(RuntimeError(message))

    def flush(self, timeout: float = 10.0) -> None:
        return None


@dataclass
class _ElasticAdapter(Adapter):
    name = "elastic"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        import elasticapm

        self._elasticapm = elasticapm
        elasticapm.instrument()
        self._client = elasticapm.Client(
            {
                "SERVICE_NAME": "arena",
                "SERVER_URL": endpoint,
                "ENVIRONMENT": options.get("environment", "arena"),
                "CENTRAL_CONFIG": "false",
                "METRICS_INTERVAL": "0ms",
                "BREAKDOWN_METRICS": "false",
                "CAPTURE_BODY": "all",
                "TRANSACTION_SAMPLE_RATE": "1.0",
                "API_REQUEST_TIME": "5s",
                "API_REQUEST_SIZE": "100kb",
                "VERIFY_SERVER_CERT": "false",
            }
        )

    def instrument_app(self, app: Any) -> None:
        from elasticapm.contrib.flask import ElasticAPM

        ElasticAPM(app, client=self._client)

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        return self._client.capture_exception(exc_info=(type(exc), exc, exc.__traceback__))

    def capture_message(self, message: str, level: str) -> Any:
        return self._client.capture_message(message)

    def flush(self, timeout: float = 10.0) -> None:
        self._client.close()


@dataclass
class _DdtraceAdapter(Adapter):
    name = "ddtrace"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        os.environ.setdefault("DD_TRACE_AGENT_URL", endpoint)
        os.environ.setdefault("DD_REMOTE_CONFIGURATION_ENABLED", "false")
        os.environ.setdefault("DD_INSTRUMENTATION_TELEMETRY_ENABLED", "false")
        os.environ.setdefault("DD_TRACE_WRITER_INTERVAL_SECONDS", "0.1")
        import ddtrace
        from ddtrace import tracer

        ddtrace.patch(flask=True)
        self._tracer = tracer

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        span = self._tracer.trace("arena.capture")
        if span is None:
            return None
        with span:
            span.set_exc_info(type(exc), exc, exc.__traceback__)
        return None

    def flush(self, timeout: float = 10.0) -> None:
        with contextlib.suppress(Exception):
            self._tracer.shutdown()


@dataclass
class _NewRelicAdapter(Adapter):
    name = "newrelic"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        host, port, _ = _split_endpoint(endpoint)
        os.environ["NEW_RELIC_LICENSE_KEY"] = "0123456789abcdef0123456789abcdef01234567"
        os.environ["NEW_RELIC_HOST"] = host
        os.environ["NEW_RELIC_PORT"] = str(port)
        os.environ["NEW_RELIC_APP_NAME"] = "arena"
        os.environ["NEW_RELIC_DEVELOPER_MODE"] = "false"
        os.environ["NEW_RELIC_SSL"] = "false"
        os.environ["NEW_RELIC_MONITOR_MODE"] = "false"
        os.environ["NEW_RELIC_LOG"] = "stdout"
        os.environ["NEW_RELIC_LOG_LEVEL"] = "error"
        os.environ["NEW_RELIC_STARTUP_TIMEOUT"] = "5.0"
        import newrelic.agent

        newrelic.agent.initialize()
        self._agent = newrelic.agent
        self._app = newrelic.agent.register_application(timeout=5.0)

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        try:
            with self._agent.BackgroundTask(self._app, name="arena.capture", group="Arena"):
                self._agent.notice_error()
        except Exception:
            return None
        return None

    def flush(self, timeout: float = 10.0) -> None:
        with contextlib.suppress(Exception):
            self._agent.shutdown_agent(timeout)


@dataclass
class _OtelAdapter(Adapter):
    name = "otel"

    def init(self, dsn: str, endpoint: str, options: dict[str, Any]) -> None:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({"service.name": "arena"})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=endpoint + "/v1/traces")
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        self._provider = provider
        self._tracer = trace.get_tracer("arena")

    def capture(self, exc: BaseException, plant: dict[str, Any]) -> Any:
        with self._tracer.start_as_current_span("arena.capture") as span:
            span.record_exception(exc)
            span.set_status(_otel_status())
        return None

    def instrument_app(self, app: Any) -> None:
        from opentelemetry.instrumentation.flask import FlaskInstrumentor

        FlaskInstrumentor().instrument_app(app)

    def flush(self, timeout: float = 10.0) -> None:
        self._provider.force_flush(int(timeout * 1000))
        self._provider.shutdown()


def _otel_status() -> Any:
    from opentelemetry.trace import Status, StatusCode

    return Status(StatusCode.ERROR)


def _sentry_options() -> Any:
    from sentry_sdk.consts import DEFAULT_OPTIONS

    return DEFAULT_OPTIONS


def _split_endpoint(endpoint: str) -> tuple[str, int, str]:
    from urllib.parse import urlsplit

    parsed = urlsplit(endpoint)
    return parsed.hostname or "127.0.0.1", parsed.port or 80, parsed.path or "/"


_FACTORIES: dict[str, Callable[[], Adapter]] = {
    "strelton": _StreltonAdapter,
    "sentry": _SentryAdapter,
    "rollbar": _RollbarAdapter,
    "bugsnag": _BugsnagAdapter,
    "honeybadger": _HoneybadgerAdapter,
    "elastic": _ElasticAdapter,
    "ddtrace": _DdtraceAdapter,
    "newrelic": _NewRelicAdapter,
    "otel": _OtelAdapter,
}


def build(name: str) -> Adapter:
    try:
        factory = _FACTORIES[name]
    except KeyError:
        raise KeyError(f"unknown sdk {name!r}") from None
    return factory()
