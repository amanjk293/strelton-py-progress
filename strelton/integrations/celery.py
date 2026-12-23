"""Celery integration via signals.

task_failure fires when a task raises and the failure is not handled inside the
task, so the event is captured with mechanism.handled = False.
"""
from __future__ import annotations


def init_app(app=None, client=None):
    import strelton
    from celery import signals

    client = client or strelton.get_client()

    def _on_failure(sender=None, task_id=None, exception=None, args=None,
                    kwargs=None, traceback=None, einfo=None, **extra):
        try:
            client.capture_exception(
                exception,
                handled=False,
                tags={"celery.task": getattr(sender, "name", str(sender)), "celery.task_id": task_id},
                extra={"celery.args": list(args or []), "celery.kwargs": dict(kwargs or {})},
            )
        except Exception:
            pass

    def _on_prerun(sender=None, task_id=None, **extra):
        try:
            client.scope.add_breadcrumb(
                category="celery", type="task", level="info",
                message="task start: %s" % getattr(sender, "name", str(sender)),
            )
        except Exception:
            pass

    signals.task_failure.connect(_on_failure, weak=False)
    signals.task_prerun.connect(_on_prerun, weak=False)
    return client
