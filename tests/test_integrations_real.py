from __future__ import annotations

import asyncio
import json
import operator
import os
import threading
import uuid
from collections.abc import Iterator
from typing import Any

import pytest

import strelton
from strelton.integrations import db, queues, schedulers, serverless

_DSN = "https://bra_real_integration_" + "f" * 24 + "@localhost/1"


@pytest.fixture
def events() -> Iterator[list[dict[str, Any]]]:
    captured: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=captured.append,
        environment="test",
        release="tests",
        tracing=True,
        traces_sample_rate=1.0,
    )
    try:
        yield captured
    finally:
        strelton.close(0.1)


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.skip(f"{name} is not configured")
    return value


def _flush() -> None:
    assert strelton.flush(2.0)


def _spans(events: list[dict[str, Any]], system: str) -> list[dict[str, Any]]:
    return [
        event
        for event in events
        if event.get("event_type") == "span"
        and event.get("attributes", {}).get("db.system") == system
    ]


def _queue_spans(events: list[dict[str, Any]], system: str) -> list[dict[str, Any]]:
    return [
        event
        for event in events
        if event.get("event_type") == "span"
        and event.get("attributes", {}).get("messaging.system") == system
    ]


def _check_ins(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get("type") == "check_in"]


def _cold_starts(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [event for event in events if event.get("type") == "lambda_cold_start"]


def test_apscheduler_real(events: list[dict[str, Any]]) -> None:
    apscheduler = pytest.importorskip("apscheduler")
    from apscheduler.schedulers.background import BackgroundScheduler

    assert apscheduler is not None
    ran = threading.Event()
    scheduler = BackgroundScheduler()
    schedulers.instrument_apscheduler(scheduler)
    scheduler.add_job(ran.set, "interval", seconds=0.05, id="real-apscheduler")
    scheduler.start()
    try:
        assert ran.wait(2.0)
    finally:
        scheduler.shutdown(wait=False)
    _flush()
    assert any(item.get("check_in_id") == "real-apscheduler" for item in _check_ins(events))


def test_rq_real(events: list[dict[str, Any]]) -> None:
    fakeredis = pytest.importorskip("fakeredis")
    rq = pytest.importorskip("rq")

    queue = rq.Queue(connection=fakeredis.FakeRedis(), is_async=False)
    wrapped = queues.instrument_rq(queue)
    job = wrapped.enqueue(
        operator.add,
        2,
        3,
        meta={"existing": "1"},
        job_id="real-rq",
    )
    assert job.id == "real-rq"
    assert job.meta["existing"] == "1"
    assert "traceparent" in job.meta["strelton"]
    _flush()
    assert _queue_spans(events, "rq")


def test_dramatiq_real(events: list[dict[str, Any]]) -> None:
    dramatiq = pytest.importorskip("dramatiq")
    from dramatiq.brokers.stub import StubBroker

    broker = queues.instrument_dramatiq(StubBroker())

    @dramatiq.actor(broker=broker)
    def add(left: int, right: int) -> int:
        return left + right

    message = add.send(2, 3)
    assert message.options["strelton"]["traceparent"]
    _flush()
    assert _queue_spans(events, "dramatiq")


def test_huey_real(events: list[dict[str, Any]]) -> None:
    huey = pytest.importorskip("huey")
    memory_huey = huey.MemoryHuey(immediate=True)

    @memory_huey.task()
    def add(left: int, right: int) -> int:
        return left + right

    result = queues.instrument_huey(memory_huey).enqueue(add.s(2, 3))
    assert result is not None and result() == 5
    _flush()
    assert _queue_spans(events, "huey")


def test_arq_real(events: list[dict[str, Any]]) -> None:
    fakeredis = pytest.importorskip("fakeredis")
    arq = pytest.importorskip("arq")

    async def run() -> None:
        client = fakeredis.aioredis.FakeRedis()
        pool = arq.connections.ArqRedis(pool_or_conn=client.connection_pool)
        wrapped = queues.instrument_arq(pool)
        job = await wrapped.enqueue_job(_arq_job, 7, _job_id="real-arq")
        assert job is not None and job.job_id == "real-arq"
        await pool.aclose()

    asyncio.run(run())
    _flush()
    assert _queue_spans(events, "arq")


def _arq_job(ctx: Any, value: int) -> int:
    return value


def test_kafka_real(events: list[dict[str, Any]]) -> None:
    try:
        import kafka
    except ImportError as exc:
        pytest.skip(f"kafka client is not importable: {exc}")
    bootstrap = _required_env("STRELTON_TEST_KAFKA_BOOTSTRAP")
    topic = f"strelton-real-{uuid.uuid4().hex[:8]}"
    producer = kafka.KafkaProducer(bootstrap_servers=bootstrap)
    try:
        wrapped = queues.instrument_kafka_producer(producer)
        future = wrapped.send(
            topic,
            b"value",
            headers=[(b"existing", b"1")],
        )
        metadata = future.get(timeout=10)
        assert metadata.topic == topic
    finally:
        producer.close()
    consumer = kafka.KafkaConsumer(
        topic,
        bootstrap_servers=bootstrap,
        auto_offset_reset="earliest",
        consumer_timeout_ms=10000,
    )
    try:
        message = next(iter(consumer))
    finally:
        consumer.close()
    headers = {
        key.decode() if isinstance(key, bytes) else key: value for key, value in message.headers
    }
    assert headers["existing"] == b"1"
    assert headers["traceparent"].startswith(b"00-")
    _flush()
    spans = _queue_spans(events, "kafka")
    assert all(span["attributes"]["messaging.system"] == "kafka" for span in spans)
    assert not any(b"traceparent" in json.dumps(span).encode() for span in spans)


def test_rabbitmq_real(events: list[dict[str, Any]]) -> None:
    pika = pytest.importorskip("pika")
    url = _required_env("STRELTON_TEST_RABBITMQ_URL")
    connection = pika.BlockingConnection(pika.URLParameters(url))
    try:
        channel = connection.channel()
        channel.queue_declare(queue="strelton-real")
        properties = pika.BasicProperties(headers={"existing": "1"})
        queues.instrument_pika(channel).basic_publish(
            "",
            "strelton-real",
            b"body",
            properties=properties,
        )
        assert properties.headers["existing"] == "1"
        assert properties.headers["traceparent"]
    finally:
        connection.close()
    _flush()
    assert _queue_spans(events, "rabbitmq")


def test_dbapi_real(events: list[dict[str, Any]]) -> None:
    sqlite3 = pytest.importorskip("sqlite3")
    original_connect = sqlite3.connect
    try:
        db.instrument_dbapi_module(sqlite3, "sqlite")
        connection = sqlite3.connect(":memory:")
        cursor = connection.cursor()
        cursor.execute("CREATE TABLE users (id INTEGER, name TEXT)")
        cursor.execute("INSERT INTO users VALUES (?, ?)", (1, "alice"))
        cursor.execute("SELECT name FROM users WHERE id = ?", (1,))
        assert cursor.fetchone() == ("alice",)
        connection.close()
    finally:
        sqlite3.connect = original_connect
    _flush()
    assert _spans(events, "sqlite")


def test_psycopg_real(events: list[dict[str, Any]]) -> None:
    psycopg = pytest.importorskip("psycopg")
    dsn = _required_env("STRELTON_TEST_POSTGRES_DSN")
    connection = psycopg.connect(dsn)
    try:
        wrapped = db.instrument_psycopg(connection)
        cursor = wrapped.cursor()
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
        cursor.execute("SELECT %s AS token", ("sk-live-abcdef1234567890",))
        assert cursor.fetchone() == ("sk-live-abcdef1234567890",)
        with pytest.raises(psycopg.Error):
            cursor.execute("SELECT * FROM strelton_missing_table")
    finally:
        connection.close()
    _flush()
    spans = _spans(events, "postgresql")
    statements = [span["attributes"].get("db.statement") for span in spans]
    assert "SELECT ? AS token" in statements
    assert not any("sk-live" in json.dumps(span) for span in spans)
    assert any(span["status"] == "error" for span in spans)


def test_pymysql_real(events: list[dict[str, Any]]) -> None:
    pymysql = pytest.importorskip("pymysql")
    host = _required_env("STRELTON_TEST_MYSQL_HOST")
    connection = pymysql.connect(
        host=host,
        port=int(os.environ.get("STRELTON_TEST_MYSQL_PORT", "3306")),
        user=os.environ.get("STRELTON_TEST_MYSQL_USER", "root"),
        password=os.environ.get("STRELTON_TEST_MYSQL_PASSWORD", "root"),
        database=os.environ.get("STRELTON_TEST_MYSQL_DATABASE", "strelton"),
    )
    try:
        wrapped = db.instrument_pymysql(connection)
        cursor = wrapped.cursor()
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
        cursor.execute("SELECT %s AS token", ("sk-live-abcdef1234567890",))
        assert cursor.fetchone() == ("sk-live-abcdef1234567890",)
        with pytest.raises(pymysql.err.ProgrammingError):
            cursor.execute("SELECT * FROM strelton_missing_table")
    finally:
        connection.close()
    _flush()
    spans = _spans(events, "mysql")
    assert [span["attributes"]["db.operation"] for span in spans] == [
        "SELECT",
        "SELECT",
        "SELECT",
    ]
    assert not any("sk-live" in json.dumps(span) for span in spans)
    assert any(span["status"] == "error" for span in spans)


def test_asyncpg_real(events: list[dict[str, Any]]) -> None:
    asyncpg = pytest.importorskip("asyncpg")
    dsn = _required_env("STRELTON_TEST_POSTGRES_URL")

    async def run() -> None:
        connection = await asyncpg.connect(dsn)
        try:
            wrapped = db.instrument_asyncpg(connection)
            assert await wrapped.fetchval("SELECT 1") == 1
            assert await wrapped.fetchval("SELECT $1::text", "sk-live-abcdef1234567890") == (
                "sk-live-abcdef1234567890"
            )
            with pytest.raises(asyncpg.UndefinedTableError):
                await wrapped.fetchval("SELECT * FROM strelton_missing_table")
        finally:
            await connection.close()

    asyncio.run(run())
    _flush()
    spans = _spans(events, "postgresql")
    assert [span["attributes"]["db.operation"] for span in spans].count("SELECT") == 3
    assert [span["attributes"]["db.method"] for span in spans] == [
        "fetchval",
        "fetchval",
        "fetchval",
    ]
    assert not any("sk-live" in json.dumps(span) for span in spans)
    assert any(span["status"] == "error" for span in spans)


def test_django_orm_real(events: list[dict[str, Any]]) -> None:
    pytest.importorskip("django")
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            ALLOWED_HOSTS=["*"],
            SECRET_KEY="test",
            DATABASES={
                "default": {
                    "ENGINE": "django.db.backends.sqlite3",
                    "NAME": ":memory:",
                }
            },
            INSTALLED_APPS=[],
        )
    import django

    django.setup()
    from django.db import connection

    with connection.execute_wrapper(db.django_execute_wrapper), connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
    _flush()
    assert _spans(events, "django")


def test_pymongo_real(events: list[dict[str, Any]]) -> None:
    pymongo = pytest.importorskip("pymongo")
    uri = _required_env("STRELTON_TEST_MONGO_URI")
    client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        collection = db.instrument_pymongo(client["strelton"]["real"])
        collection.delete_many({})
        collection.insert_one({"value": 1, "token": "sk-live-abcdef1234567890"})
        assert collection.find_one({"value": 1})["value"] == 1
        assert collection.count_documents({"value": 1}) == 1
    finally:
        client.close()
    _flush()
    spans = _spans(events, "mongodb")
    assert {"find_one", "insert_one", "count_documents"} <= {
        span["attributes"].get("db.operation") for span in spans
    }
    assert not any("sk-live" in json.dumps(span) for span in spans)


def test_redis_real(events: list[dict[str, Any]]) -> None:
    redis = pytest.importorskip("redis")
    url = _required_env("STRELTON_TEST_REDIS_URL")
    client = redis.Redis.from_url(url)
    try:
        wrapped = db.instrument_redis(client)
        wrapped.execute_command("SET", "strelton-real", "1")
        assert wrapped.execute_command("GET", "strelton-real") == b"1"
        pipeline = wrapped.pipeline()
        pipeline.set("strelton-real-pipeline", "sk-live-abcdef1234567890")
        pipeline.get("strelton-real-pipeline")
        assert pipeline.execute() == [True, b"sk-live-abcdef1234567890"]
    finally:
        client.close()
    _flush()
    assert _spans(events, "redis")


def test_aws_lambda_real(events: list[dict[str, Any]]) -> None:
    powertools = pytest.importorskip("aws_lambda_powertools")
    from aws_lambda_powertools.utilities.typing import LambdaContext

    assert powertools is not None
    saved = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    os.environ["AWS_LAMBDA_FUNCTION_NAME"] = "strelton-real"
    serverless._COLD = True
    try:

        @serverless.lambda_handler
        def handler(event: dict[str, Any], context: LambdaContext) -> int:
            return int(event["value"]) + 1

        context = LambdaContext()
        context._function_name = "strelton-real"
        context._aws_request_id = "request-real"
        assert handler({"value": 41}, context) == 42
    finally:
        if saved is None:
            os.environ.pop("AWS_LAMBDA_FUNCTION_NAME", None)
        else:
            os.environ["AWS_LAMBDA_FUNCTION_NAME"] = saved
    _flush()
    assert any(
        item.get("runtime") == "aws_lambda" for item in _cold_starts(events)
    )


def test_azure_functions_real(events: list[dict[str, Any]]) -> None:
    azure = pytest.importorskip("azure.functions")
    from azure.functions import Context, HttpRequest

    class RealContext(Context):
        @property
        def function_directory(self) -> str:
            return "/tmp"

        @property
        def function_name(self) -> str:
            return "strelton-real"

        @property
        def invocation_id(self) -> str:
            return "invocation-real"

        @property
        def retry_context(self) -> Any:
            return None

        @property
        def thread_local_storage(self) -> Any:
            return None

        @property
        def trace_context(self) -> Any:
            return None

    assert azure is not None
    serverless._COLD = True
    request = HttpRequest(
        method="GET",
        url="http://localhost/api/real",
        headers={},
        params={},
        body=b"",
    )

    @serverless.azure_function_handler
    def handler(req: HttpRequest, context: Context) -> str:
        return req.url

    assert handler(request, RealContext()) == "http://localhost/api/real"
    _flush()
    assert any(
        item.get("runtime") == "azure_functions" for item in _cold_starts(events)
    )
