from __future__ import annotations

import time
from typing import Any

import strelton
from strelton.ops.remote_config import RemoteConfig


def test_remote_config_preserves_traces_sampler() -> None:
    calls: list[dict[str, Any]] = []

    def sampler(context: dict[str, Any]) -> bool:
        calls.append(context)
        return False

    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_remote_sampler@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        traces_sampler=sampler,
        default_integrations=False,
    )
    try:
        remote = RemoteConfig(
            version=1,
            issued_at=time.time(),
            expires_at=time.time() + 60.0,
            settings={},
            sampling={"traces": 1.0},
        )
        assert strelton.apply_remote_config(remote) is True

        with strelton.start_transaction("after-remote", op="http.server") as span:
            assert span.sampled is False
        assert calls
        assert calls[-1]["transaction_context"]["name"] == "after-remote"
    finally:
        strelton.close(0.5)
