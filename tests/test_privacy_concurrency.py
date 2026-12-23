from __future__ import annotations

import json
import threading
from typing import Any

import strelton

SECRETS = [
    "ghp_" + "a" * 36,
    "glpat-" + "b" * 24,
    "lin_api_" + "y" * 40,
    "hvs." + "A" * 40,
    "dop_v1_" + "1" * 64,
    "key-" + "3" * 32,
    "SK" + "4" * 32,
    "npm_" + "c" * 36,
]


def test_concurrent_capture_redacts_every_secret() -> None:
    total = 1600
    workers = 8
    events: list[dict[str, Any]] = []
    lock = threading.Lock()

    def handler(event: dict[str, Any]) -> None:
        with lock:
            events.append(event)

    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=handler,
        max_queue=total * 2,
    )
    try:

        def work(worker: int) -> None:
            for offset in range(total // workers):
                secret = SECRETS[offset % len(SECRETS)]
                strelton.capture_message(
                    f"worker {worker} iter {offset} token {secret}"
                )
                strelton.capture_event(
                    {
                        "message": secret,
                        "extra": {"token": secret, "nested": {"k": secret}},
                    }
                )

        threads = [
            threading.Thread(target=work, args=(worker,))
            for worker in range(workers)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert strelton.flush(30.0) is True
        stats = strelton.stats()
        assert stats["dropped"] == 0
        assert len(events) == total * 2
        encoded = json.dumps(events, default=str)
        for secret in SECRETS:
            assert secret not in encoded, "leaked secret under concurrency"
        assert "[Filtered]" in encoded
    finally:
        strelton.close(5.0)
