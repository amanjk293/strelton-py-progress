from __future__ import annotations

import socket

from strelton.observability.transport import Transport, TransportConfig
from tools.delivery_proof import ProofConfig, run, run_fork_check


def test_inline_delivery_proof_is_deterministic_and_lossless() -> None:
    config = ProofConfig(seeds=25, events=20, mode="inline", spool=True)
    first = run(config)
    second = run(config)
    assert first["ok"] is True, first["failed_seeds"]
    deterministic = (
        "mode",
        "seeds",
        "events",
        "delivered",
        "dropped",
        "rejected",
        "failed_seeds",
    )
    assert {key: first[key] for key in deterministic} == {
        key: second[key] for key in deterministic
    }
    assert first["delivered"] + first["dropped"] + first["rejected"] <= first["events"]


def test_threaded_delivery_proof_keeps_every_event_accounted() -> None:
    config = ProofConfig(seeds=10, events=24, mode="thread", spool=True)
    result = run(config)
    assert result["ok"] is True, result["failed_seeds"]
    assert result["max_send_ms"] < 500.0
    assert result["max_flush_ms"] < 2_500.0


def test_delivery_proof_fork_child_starts_a_clean_transport() -> None:
    fork = run_fork_check(ProofConfig(seeds=1, events=10, mode="thread"))
    assert fork["ok"] is True, fork


def test_close_does_not_overcount_a_dead_sink() -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    transport = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{port}/api/demo/envelope",
            mode="thread",
            workers=4,
            batch_size=16,
            max_queue=1_000,
            max_retries=0,
            timeout=0.05,
        )
    )
    total = 200
    for index in range(total):
        assert transport.send({"event_id": f"dead-{index}"})
    result = transport.close(2.0)
    stats = transport.stats()
    assert result["stopped"] is True
    assert result["shutdown_remaining"] <= total
    assert stats["generated"] == total
    assert stats["balanced"] is True
    assert stats["dropped"] <= total
    assert stats["dropped"] == sum(stats["drop_reasons"].values())
    assert stats["sent"] + stats["dropped"] + stats["rejected"] == total
