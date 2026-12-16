from __future__ import annotations

from strelton.core.contexts import default_contexts


def test_default_contexts_describe_runtime_os_and_device():
    contexts = default_contexts()
    assert contexts["runtime"]["implementation"]
    assert contexts["os"]["name"]
    assert contexts["device"]["processor_count"] >= 1
