import json
from types import SimpleNamespace

from strelton.ops.kube_health import (
    install_kubernetes_instrumentation,
    kube_health_event,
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


def main() -> int:
    pods = [
        SimpleNamespace(
            status=SimpleNamespace(
                phase="Running", container_statuses=[_container(3)]
            )
        ),
        SimpleNamespace(
            status=SimpleNamespace(
                phase="Pending",
                container_statuses=[_container(0, False, "CrashLoopBackOff")],
            )
        ),
    ]
    health = summarize_pods(pods)
    events: list[dict] = []
    event = kube_health_event(health, handler=events.append)

    class CoreV1Api:
        def list_namespaced_pod(self, namespace):
            return SimpleNamespace(items=pods)

    patched = install_kubernetes_instrumentation(
        {"kubernetes.client": SimpleNamespace(CoreV1Api=CoreV1Api)},
        handler=events.append,
    )
    CoreV1Api().list_namespaced_pod("default")
    checks = {
        "summary": health.total == 2
        and health.running == 1
        and health.pending == 1
        and health.restarts == 3
        and health.crashloop == 1
        and health.not_ready == 1,
        "event": event["type"] == "kube_health" and event["total"] == 2,
        "instrumented": "kubernetes.client.CoreV1Api.list_namespaced_pod" in patched
        and events[-1]["type"] == "kube_health"
        and events[-1]["status"] == "ok",
    }
    print(json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
