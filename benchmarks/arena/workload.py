from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

SECRETS = {
    "github": "ghp_" + "9fQ2xV7mR4tL8kP3nB6cD1sW5yH0jZ2aA4e",
    "aws_key": "AKIAIOSFODNN7" + "EXAMPLE",
    "aws_secret": "wJalrXUtnFEMI/" + "K7MDENG/bPxRfiCYEXAMPLEKEY",
    "stripe": "sk_live_" + "51H8Yq2Kj9LmN3pQr7StUvWxyzAbCdEfGh",
    "slack": "xoxb-2847561930-" + "8273645192-Kd83hFj29skLqpZx7NvbWq1Y",
    "password_inline": "password=Hunter2!Tr0ub4dor",
    "jwt": (
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0"
        ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    ),
    "postgres": "postgres://app_user:S3cr3tP4ssw0rd@db.internal:5432/orders",
    "redis": "redis://:N0t4RealT0ken99@cache.internal:6379/0",
    "bearer": "Bearer 7d8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f",
    "credit_card": "4539578763621486",
    "private_key": "-----BEGIN RSA PRIVATE KEY-----" + "MIIEowIBAAKCAQEA",
}

SAFE_TEXT = {
    "order": "order 48213 for customer 9912 total 149.99 EUR",
    "email": "notification sent to alice.chen@example.com",
    "uuid": "request 7f9c2a41-8e3d-4b6a-9c1f-2d5e8a7b3c90 completed",
    "path": "wrote report to /srv/app/reports/2026-12.csv",
    "ip": "client 203.0.113.42 reached the checkout step",
    "duration": "query finished in 128.4 ms after 3 retries",
}


@dataclass(frozen=True)
class Plant:
    id: str
    category: str
    context: str
    exc_type: str
    message: str
    depth: int = 3
    handled: bool = True
    secrets: tuple[str, ...] = ()
    safe_text: tuple[str, ...] = ()
    chain: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)

    def payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "context": self.context,
            "exc_type": self.exc_type,
            "depth": self.depth,
        }


class PaymentDeclinedError(RuntimeError):
    pass


class InventoryOutOfStockError(RuntimeError):
    pass


class UpstreamRateLimitedError(RuntimeError):
    pass


class QuotaExceededError(RuntimeError):
    pass


class ConfigMissingError(RuntimeError):
    pass


def _make(exc_type: str, message: str) -> BaseException:
    simple = {
        "ZeroDivisionError": ZeroDivisionError,
        "KeyError": KeyError,
        "TypeError": TypeError,
        "ValueError": ValueError,
        "AttributeError": AttributeError,
        "IndexError": IndexError,
        "FileNotFoundError": FileNotFoundError,
        "PermissionError": PermissionError,
        "ConnectionError": ConnectionError,
        "TimeoutError": TimeoutError,
        "MemoryError": MemoryError,
        "RecursionError": RecursionError,
        "AssertionError": AssertionError,
        "RuntimeError": RuntimeError,
        "OSError": OSError,
        "UnicodeDecodeError": UnicodeDecodeError,
        "JSONDecodeError": json.JSONDecodeError,
        "PaymentDeclinedError": PaymentDeclinedError,
        "InventoryOutOfStockError": InventoryOutOfStockError,
        "UpstreamRateLimitedError": UpstreamRateLimitedError,
        "QuotaExceededError": QuotaExceededError,
        "ConfigMissingError": ConfigMissingError,
    }
    if exc_type == "UnicodeDecodeError":
        return UnicodeDecodeError("utf-8", b"\xff\xfe\x00", 0, 1, message)
    if exc_type == "JSONDecodeError":
        return json.JSONDecodeError(message, "{bad json", 0)
    if exc_type == "FileNotFoundError":
        return FileNotFoundError(2, message, "/srv/app/config/settings.yaml")
    if exc_type == "PermissionError":
        return PermissionError(13, message, "/var/log/app/worker.log")
    if exc_type == "OSError":
        return OSError(28, message)
    return simple[exc_type](message)


def _deep(depth: int, exc: BaseException) -> None:
    if depth <= 0:
        raise exc
    _deep(depth - 1, exc)


def raise_plant(plant: Plant) -> None:
    exc = _make(plant.exc_type, plant.message)
    if plant.chain:
        cause: BaseException = _make("RuntimeError", plant.chain[-1])
        for link in reversed(plant.chain[:-1]):
            wrapper = _make("RuntimeError", link)
            wrapper.__cause__ = cause
            cause = wrapper
        exc.__cause__ = cause
    _deep(plant.depth, exc)


def build_plants() -> list[Plant]:
    plants: list[Plant] = []

    unhandled = [
        ("ZeroDivisionError", "division by zero in invoice total"),
        ("KeyError", "'customer_id' missing from checkout payload"),
        ("TypeError", "unsupported operand type(s) for +: 'int' and 'NoneType'"),
        ("ValueError", "invalid literal for int() with base 10: 'twelve'"),
        ("AttributeError", "'NoneType' object has no attribute 'items'"),
        ("IndexError", "list index out of range in batch split"),
        ("FileNotFoundError", "No such file or directory"),
        ("PermissionError", "Permission denied"),
        ("ConnectionError", "connection refused to postgres:5432"),
        ("TimeoutError", "upstream payment api exceeded 5000 ms"),
        ("AssertionError", "invariant failed: balance must stay >= 0"),
        ("RuntimeError", "worker pool exhausted"),
        ("MemoryError", "unable to allocate 512 MiB for batch buffer"),
        ("RecursionError", "maximum recursion depth exceeded while resolving links"),
        ("OSError", "No space left on device"),
        ("UnicodeDecodeError", "invalid start byte in uploaded csv"),
        ("JSONDecodeError", "Expecting value"),
        ("PaymentDeclinedError", "card declined by issuer code 51"),
        ("InventoryOutOfStockError", "sku 88213 has 0 units left"),
        ("UpstreamRateLimitedError", "payments api returned 429 after 3 retries"),
        ("QuotaExceededError", "tenant 9912 exceeded monthly api quota"),
        ("ConfigMissingError", "STRIPE_WEBHOOK_SECRET is not set"),
    ]
    for exc_type, message in unhandled:
        plants.append(
            Plant(
                id=f"unhandled/{exc_type}",
                category="unhandled",
                context="cli_entry",
                exc_type=exc_type,
                message=message,
                handled=False,
            )
        )

    thread_contexts = ["thread_worker", "thread_pool_2", "thread_pool_7", "thread_io"]
    for index, context in enumerate(thread_contexts):
        exc_type, message = unhandled[index]
        plants.append(
            Plant(
                id=f"thread/{context}/{exc_type}",
                category="thread",
                context=context,
                exc_type=exc_type,
                message=f"{message} (thread {context})",
                handled=True,
            )
        )

    async_contexts = ["asyncio_task", "asyncio_gather", "asyncio_queue", "asyncio_timeout"]
    for index, context in enumerate(async_contexts):
        exc_type, message = unhandled[4 + index]
        plants.append(
            Plant(
                id=f"async/{context}/{exc_type}",
                category="async",
                context=context,
                exc_type=exc_type,
                message=f"{message} (async {context})",
                handled=True,
            )
        )

    job_contexts = [
        "celery_task_charge",
        "celery_task_export",
        "celery_beat_cleanup",
        "rq_job_reindex",
    ]
    for index, context in enumerate(job_contexts):
        exc_type, message = unhandled[8 + index]
        plants.append(
            Plant(
                id=f"job/{context}/{exc_type}",
                category="background_job",
                context=context,
                exc_type=exc_type,
                message=f"{message} (job {context})",
                handled=True,
            )
        )

    log_cases = [
        ("ERROR", "failed to charge card for order 48213"),
        ("CRITICAL", "database connection pool exhausted"),
        ("WARNING", "retrying webhook delivery attempt 4 of 5"),
        ("ERROR", "unhandled exception in request handler"),
        ("CRITICAL", "disk usage at 97 percent on /var/data"),
        ("ERROR", "cache stampede detected for key products:featured"),
    ]
    for index, (level, message) in enumerate(log_cases):
        plants.append(
            Plant(
                id=f"logging/{level}/{index}",
                category="logging",
                context="logging",
                exc_type="RuntimeError",
                message=message,
                handled=True,
                extra={"level": level.lower()},
            )
        )

    chains = [
        ("charge_card", "card declined by issuer", "payment_gateway_error"),
        ("load_profile", "profile row missing", "lookup_failed"),
        ("send_email", "smtp refused connection", "notification_failed"),
        ("reserve_stock", "sku not in warehouse index", "inventory_lookup_failed"),
        ("apply_discount", "coupon expired", "pricing_failed"),
        ("sync_inventory", "upstream timeout", "erp_sync_failed"),
    ]
    for outer, inner, middle in chains:
        plants.append(
            Plant(
                id=f"chained/{outer}",
                category="chained",
                context="cli_entry",
                exc_type="RuntimeError",
                message=outer,
                handled=True,
                chain=(middle, inner),
            )
        )

    groups = [
        ("validate_order", "invalid quantity -3", "insufficient stock 0"),
        ("settle_batch", "currency mismatch EUR vs USD", "rounding drift 0.02"),
        ("parse_feed", "malformed row 42", "duplicate key sku 9912"),
        ("upload_asset", "checksum mismatch", "content type not allowed"),
    ]
    for group_index, messages in enumerate(groups):
        for position, message in enumerate(messages):
            plants.append(
                Plant(
                    id=f"grouped/{group_index}/{position}",
                    category="grouped",
                    context="cli_entry",
                    exc_type="ValueError",
                    message=message,
                    handled=True,
                    extra={"group": f"batch_{group_index}"},
                )
            )

    warnings = [
        "DeprecationWarning: strelton.old_api is deprecated",
        "UserWarning: pkg_resources is deprecated as an API",
        "RuntimeWarning: coroutine 'send' was never awaited",
        "ResourceWarning: unclosed file <_io.TextIOWrapper>",
        "FutureWarning: DataFrame.append is deprecated",
        "SyntaxWarning: invalid escape sequence '\\d'",
    ]
    for index, message in enumerate(warnings):
        plants.append(
            Plant(
                id=f"warning/{index}",
                category="warning",
                context="warning",
                exc_type="UserWarning",
                message=message,
                handled=True,
            )
        )

    exit_cases = [
        ("SystemExit", "exit code 2 from argument parsing"),
        ("SystemExit", "exit code 1 after failed migration"),
        ("KeyboardInterrupt", "operator pressed ctrl-c during batch"),
    ]
    for index, (exc_type, message) in enumerate(exit_cases):
        plants.append(
            Plant(
                id=f"exit/{index}/{exc_type}",
                category="crash_at_exit",
                context="cli_exit",
                exc_type=exc_type,
                message=message,
                handled=False,
            )
        )

    fork_cases = [
        ("ZeroDivisionError", "division by zero in forked child"),
        ("KeyError", "'job_id' missing in forked worker"),
    ]
    for index, (exc_type, message) in enumerate(fork_cases):
        plants.append(
            Plant(
                id=f"fork/{index}/{exc_type}",
                category="fork",
                context="forked_child",
                exc_type=exc_type,
                message=message,
                handled=False,
            )
        )

    timeout_cases = [
        ("TimeoutError", "db query took 6000 ms, limit 5000 ms"),
        ("TimeoutError", "http call to inventory api timed out"),
        ("ConnectionError", "read timeout while streaming export"),
        ("OSError", "socket timeout after 30 s"),
    ]
    for index, (exc_type, message) in enumerate(timeout_cases):
        plants.append(
            Plant(
                id=f"timeout/{index}/{exc_type}",
                category="timeout",
                context="cli_entry",
                exc_type=exc_type,
                message=message,
                handled=True,
            )
        )

    db_cases = [
        ("ConnectionError", "could not connect to postgres at db.internal:5432"),
        ("RuntimeError", "deadlock detected on table orders"),
        ("RuntimeError", "duplicate key value violates unique constraint"),
        ("OSError", "too many connections, max 100"),
        ("TimeoutError", "lock wait timeout exceeded on row 9912"),
        ("ValueError", "column 'total_amount' does not exist"),
    ]
    for index, (exc_type, message) in enumerate(db_cases):
        plants.append(
            Plant(
                id=f"database/{index}/{exc_type}",
                category="database",
                context="db_session",
                exc_type=exc_type,
                message=message,
                handled=True,
            )
        )

    http_cases = [
        ("ConnectionError", "GET https://api.partner.example/v2/orders failed: 502"),
        ("TimeoutError", "POST https://api.partner.example/v2/pay timed out"),
        ("RuntimeError", "401 from https://api.partner.example/v2/auth"),
        ("RuntimeError", "429 rate limited by https://api.partner.example/v2/search"),
        ("RuntimeError", "503 from https://cdn.example/assets/app.js"),
        ("ValueError", "invalid json from https://api.partner.example/v2/status"),
    ]
    for index, (exc_type, message) in enumerate(http_cases):
        plants.append(
            Plant(
                id=f"http/{index}/{exc_type}",
                category="http",
                context="http_client",
                exc_type=exc_type,
                message=message,
                handled=True,
            )
        )

    secret_plants = [
        ("github", "auth failed using token {github}"),
        ("aws", "s3 upload rejected for key {aws_key} secret {aws_secret}"),
        ("stripe", "charge failed with {stripe}"),
        ("slack", "webhook post failed with {slack}"),
        ("password", "login failed for {password_inline}"),
        ("jwt", "jwt validation failed for {jwt}"),
        ("postgres", "cannot connect using {postgres}"),
        ("redis", "cache error using {redis}"),
        ("bearer", "upstream rejected {bearer}"),
        ("credit_card", "payment declined for card {credit_card}"),
        ("private_key", "signing failed with {private_key}"),
    ]
    for name, template in secret_plants:
        plants.append(
            Plant(
                id=f"secret/{name}",
                category="privacy",
                context="cli_entry",
                exc_type="RuntimeError",
                message=template.format(**SECRETS),
                handled=True,
                secrets=tuple(
                    SECRETS[key] for key in SECRETS if SECRETS[key] in template.format(**SECRETS)
                ),
            )
        )

    for name, text in SAFE_TEXT.items():
        plants.append(
            Plant(
                id=f"safe_text/{name}",
                category="privacy_safe",
                context="cli_entry",
                exc_type="RuntimeError",
                message=text,
                handled=True,
                safe_text=(text,),
            )
        )

    return plants


PLANTS = build_plants()
PLANT_BY_ID = {plant.id: plant for plant in PLANTS}


def plant_index() -> dict[str, Any]:
    by_category: dict[str, int] = {}
    for plant in PLANTS:
        by_category[plant.category] = by_category.get(plant.category, 0) + 1
    return {"total": len(PLANTS), "by_category": by_category}


def raiser(plant: Plant) -> Callable[[], None]:
    def run() -> None:
        raise_plant(plant)

    return run
