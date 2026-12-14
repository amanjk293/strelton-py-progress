from __future__ import annotations

import functools
import importlib
import sys
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable, Optional

from strelton.core.import_hook import register_import_callback
from strelton.observability.tracing import start_span

_MARKER = "__strelton_kubernetes__"


@dataclass(frozen=True)
class KubeHealth:
    total: int = 0
    running: int = 0
    pending: int = 0
    failed: int = 0
    succeeded: int = 0
    restarts: int = 0
    crashloop: int = 0
    image_pull: int = 0
    not_ready: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "running": self.running,
            "pending": self.pending,
            "failed": self.failed,
            "succeeded": self.succeeded,
            "restarts": self.restarts,
            "crashloop": self.crashloop,
            "image_pull": self.image_pull,
            "not_ready": self.not_ready,
        }


def _waiting_reason(container: Any) -> str:
    state = getattr(container, "state", None)
    waiting = getattr(state, "waiting", None)
    return str(getattr(waiting, "reason", "") or "")


def summarize_pods(pods: Any) -> KubeHealth:
    total = running = pending = failed = succeeded = restarts = 0
    crashloop = image_pull = not_ready = 0
    for pod in pods or ():
        total += 1
        status = getattr(pod, "status", None)
        phase = str(getattr(status, "phase", "") or "").lower()
        if phase == "running":
            running += 1
        elif phase == "pending":
            pending += 1
        elif phase == "failed":
            failed += 1
        elif phase == "succeeded":
            succeeded += 1
        containers = getattr(status, "container_statuses", None) or ()
        ready = True
        for container in containers:
            restarts += int(getattr(container, "restart_count", 0) or 0)
            reason = _waiting_reason(container)
            if reason == "CrashLoopBackOff":
                crashloop += 1
            elif reason in {"ImagePullBackOff", "ErrImagePull"}:
                image_pull += 1
            if not getattr(container, "ready", False):
                ready = False
        if containers and not ready:
            not_ready += 1
    return KubeHealth(
        total=total,
        running=running,
        pending=pending,
        failed=failed,
        succeeded=succeeded,
        restarts=restarts,
        crashloop=crashloop,
        image_pull=image_pull,
        not_ready=not_ready,
    )


def collect_kube_health(
    client: Optional[Any] = None,
    *,
    namespace: Optional[str] = None,
) -> KubeHealth:
    if client is None:
        kube_client = importlib.import_module("kubernetes.client")
        kube_config = importlib.import_module("kubernetes.config")

        try:
            kube_config.load_incluster_config()
        except Exception:
            kube_config.load_kube_config()
        client = kube_client.CoreV1Api()
    if namespace is not None:
        result = client.list_namespaced_pod(namespace)
    else:
        result = client.list_pod_for_all_namespaces()
    return summarize_pods(getattr(result, "items", ()))


def kube_health_event(
    health: Optional[KubeHealth] = None,
    *,
    client: Optional[Any] = None,
    namespace: Optional[str] = None,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> dict[str, Any]:
    current = (
        collect_kube_health(client, namespace=namespace) if health is None else health
    )
    event = {"type": "kube_health", **current.as_dict()}
    if handler is not None:
        handler(event)
    return event


def _patch(
    cls: Any,
    method: str,
    handler: Optional[Callable[[dict[str, Any]], Any]],
) -> bool:
    original = getattr(cls, method, None)
    if not callable(original) or getattr(original, _MARKER, False):
        return False

    @functools.wraps(original)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        span = start_span(
            "kubernetes pods",
            op="kube.health",
            attributes={"kube.operation": method},
            bind=False,
        )
        try:
            result = original(self, *args, **kwargs)
        except Exception as exc:
            span.set_status("error", type(exc).__name__)
            span.finish()
            if handler is not None:
                handler(
                    {
                        "type": "kube_health",
                        "status": "error",
                        "error_type": type(exc).__name__,
                        "duration_ms": round(
                            (time.perf_counter() - started) * 1000.0, 3
                        ),
                    }
                )
            raise
        health = summarize_pods(getattr(result, "items", ()))
        span.set_attribute("kube.total", health.total)
        span.set_attribute("kube.restarts", health.restarts)
        span.set_attribute("kube.crashloop", health.crashloop)
        span.set_status("ok")
        span.finish()
        if handler is not None:
            handler(
                {
                    "type": "kube_health",
                    "status": "ok",
                    "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
                    **health.as_dict(),
                }
            )
        return result

    setattr(wrapper, _MARKER, True)
    try:
        setattr(cls, method, wrapper)
    except (AttributeError, TypeError):
        return False
    return True


def _on_kubernetes_import(name: str) -> None:
    if name.split(".", 1)[0] == "kubernetes":
        install_kubernetes_instrumentation()


def install_kubernetes_instrumentation(
    modules: Optional[Mapping[str, Any]] = None,
    *,
    handler: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> list[str]:
    register_import_callback(_on_kubernetes_import)
    module = (
        modules.get("kubernetes.client")
        if modules is not None
        else sys.modules.get("kubernetes.client")
    )
    if module is None:
        return []
    api = getattr(module, "CoreV1Api", None)
    if api is None:
        return []
    patched: list[str] = []
    for method in ("list_namespaced_pod", "list_pod_for_all_namespaces"):
        if _patch(api, method, handler):
            patched.append(f"kubernetes.client.CoreV1Api.{method}")
    return patched


__all__ = [
    "KubeHealth",
    "collect_kube_health",
    "install_kubernetes_instrumentation",
    "kube_health_event",
    "summarize_pods",
]
