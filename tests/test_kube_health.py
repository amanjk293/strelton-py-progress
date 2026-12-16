from types import SimpleNamespace

from strelton.observability.tracing import configure_tracing, set_span_sink
from strelton.ops.kube_health import (
    collect_kube_health,
    install_kubernetes_instrumentation,
    summarize_pods,
)


def _container(restart_count=0, ready=True, reason=None):
    return SimpleNamespace(
        restart_count=restart_count,
        ready=ready,
        state=SimpleNamespace(
            waiting=SimpleNamespace(reason=reason) if reason is not None else None
        ),
    )


def _pods():
    return [
        SimpleNamespace(
            status=SimpleNamespace(
                phase="Running", container_statuses=[_container(2)]
            )
        ),
        SimpleNamespace(
            status=SimpleNamespace(
                phase="Running",
                container_statuses=[_container(0, False, "CrashLoopBackOff")],
            )
        ),
        SimpleNamespace(
            status=SimpleNamespace(
                phase="Pending",
                container_statuses=[_container(0, False, "ImagePullBackOff")],
            )
        ),
    ]


def test_summarize_pods_reports_restarts_and_failure_reasons():
    health = summarize_pods(_pods())
    assert health.total == 3
    assert health.running == 2
    assert health.pending == 1
    assert health.restarts == 2
    assert health.crashloop == 1
    assert health.image_pull == 1
    assert health.not_ready == 2


def test_kubernetes_client_instrumentation_emits_health_event():
    class CoreV1Api:
        def list_namespaced_pod(self, namespace):
            return SimpleNamespace(items=_pods())

    events = []
    spans = []
    configure_tracing(True, 1.0)
    set_span_sink(spans.append)
    try:
        patched = install_kubernetes_instrumentation(
            {"kubernetes.client": SimpleNamespace(CoreV1Api=CoreV1Api)},
            handler=events.append,
        )
        assert "kubernetes.client.CoreV1Api.list_namespaced_pod" in patched
        CoreV1Api().list_namespaced_pod("default")
    finally:
        set_span_sink(None)
    assert events[-1]["type"] == "kube_health"
    assert events[-1]["total"] == 3
    assert events[-1]["restarts"] == 2
    assert spans[-1]["op"] == "kube.health"
    assert (
        install_kubernetes_instrumentation(
            {"kubernetes.client": SimpleNamespace(CoreV1Api=CoreV1Api)},
            handler=events.append,
        )
        == []
    )


def test_collect_kube_health_accepts_namespace():
    class Client:
        def list_namespaced_pod(self, namespace):
            assert namespace == "prod"
            return SimpleNamespace(items=_pods())

    assert collect_kube_health(Client(), namespace="prod").total == 3
