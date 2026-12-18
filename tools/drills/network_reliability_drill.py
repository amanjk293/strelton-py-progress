import json
import socket

from ingest.simulator import IngestServer

from strelton.transport import Priority, Transport, TransportConfig


def _closed_port() -> int:
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def main() -> int:
    checks: dict[str, bool] = {}
    checks.update(_retry_and_idempotency())
    checks.update(_connection_failures())
    checks.update(_rate_limits())
    checks.update(_buffering_and_flush())
    checks.update(_queue_overflow_is_counted())
    print(json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


def _retry_and_idempotency() -> dict[str, bool]:
    server = IngestServer(fault="status500").start()
    try:
        transport = Transport(
            TransportConfig(
                endpoint=server.base_url,
                mode="inline",
                max_retries=1,
                base_backoff=0.001,
                max_backoff=0.002,
                breaker_threshold=10,
            )
        )
        try:
            ok = transport.send({"event_id": "retry-1", "message": "x"})
            stats = transport.stats()
        finally:
            transport.close()
        requests = server.requests()
        return {
            "retry": not ok and stats["retries"] >= 1 and stats["failed"] >= 1,
            "retry_idempotency_key": len(requests) >= 2
            and all(
                request["headers"].get("X-Strelton-Event-Id") == "retry-1"
                for request in requests[:2]
            ),
        }
    finally:
        server.stop()


def _connection_failures() -> dict[str, bool]:
    close_server = IngestServer(fault="close").start()
    try:
        close_transport = Transport(
            TransportConfig(
                endpoint=close_server.base_url,
                mode="inline",
                max_retries=0,
                timeout=0.5,
            )
        )
        try:
            close_ok = close_transport.send({"message": "close"})
            close_stats = close_transport.stats()
        finally:
            close_transport.close()
    finally:
        close_server.stop()

    unavailable = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{_closed_port()}/events",
            mode="inline",
            max_retries=0,
            timeout=0.2,
        )
    )
    try:
        unavailable_ok = unavailable.send({"message": "unavailable"})
        unavailable_stats = unavailable.stats()
    finally:
        unavailable.close()

    slow_server = IngestServer(fault="slow", slow_seconds=0.2).start()
    try:
        timeout_transport = Transport(
            TransportConfig(
                endpoint=slow_server.base_url,
                mode="inline",
                max_retries=0,
                timeout=0.02,
            )
        )
        try:
            timeout_ok = timeout_transport.send({"message": "timeout"})
            timeout_stats = timeout_transport.stats()
        finally:
            timeout_transport.close()
    finally:
        slow_server.stop()

    return {
        "connection_closed": not close_ok and close_stats["failed"] >= 1,
        "server_unavailable": not unavailable_ok
        and unavailable_stats["failed"] >= 1,
        "timeout": not timeout_ok and timeout_stats["failed"] >= 1,
    }


def _rate_limits() -> dict[str, bool]:
    server = IngestServer(fault="status429").start()
    try:
        transport = Transport(
            TransportConfig(
                endpoint=server.base_url,
                mode="inline",
                max_retries=0,
                timeout=0.5,
            )
        )
        try:
            first = transport.send({"message": "first"})
            second = transport.send({"message": "second"})
            stats = transport.stats()
        finally:
            transport.close()
        return {
            "rate_limit": not first
            and not second
            and stats["rate_limited"] >= 1
            and stats["rate_limit_reason"] == "http_429"
        }
    finally:
        server.stop()


def _buffering_and_flush() -> dict[str, bool]:
    server = IngestServer().start()
    try:
        transport = Transport(
            TransportConfig(endpoint=server.base_url, mode="thread", max_queue=2000)
        )
        try:
            accepted = [
                transport.send({"message": f"buffered-{index}"}, Priority.ERROR)
                for index in range(500)
            ]
            flushed = transport.flush(10.0)
            stats = transport.stats()
        finally:
            transport.close()
        delivered = len(server.requests())
        return {
            "buffering": all(accepted)
            and stats["dropped"] == 0
            and stats["sent"] == 500,
            "flush": flushed and delivered >= 500 and stats["queued"] == 0,
        }
    finally:
        server.stop()


def _queue_overflow_is_counted() -> dict[str, bool]:
    server = IngestServer(fault="slow", slow_seconds=0.2).start()
    try:
        transport = Transport(
            TransportConfig(
                endpoint=server.base_url,
                mode="thread",
                max_queue=5,
                timeout=0.01,
                max_retries=0,
                spool_on_overflow=False,
            )
        )
        try:
            accepted = [
                transport.send({"message": f"overflow-{index}"})
                for index in range(200)
            ]
            stats = transport.stats()
        finally:
            transport.close()
        accounted = (
            stats["sent"] + stats["failed"] + stats["dropped"] + stats["queued"]
        )
        return {
            "overflow_counted": stats["dropped"] > 0
            and not all(accepted)
            and accounted == 200
        }
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
