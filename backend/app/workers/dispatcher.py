from __future__ import annotations

import threading
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import logger
from app.orchestration.engine import execute_approved_workflow


def _redis_broker_available() -> bool:
    try:
        import redis

        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.3)
        return bool(client.ping())
    except Exception:
        return False


def dispatch_workflow_execution(workflow_id: str, run_sync: bool = False) -> str:
    """
    Dispatch workflow execution to Celery+Redis when available,
    or execute via in-process background thread (or synchronously when requested).
    """
    if run_sync:
        db = SessionLocal()
        try:
            execute_approved_workflow(db, workflow_id)
        finally:
            db.close()
        return "synchronous"

    if _redis_broker_available():
        try:
            from app.workers.celery_app import execute_workflow_task

            execute_workflow_task.delay(workflow_id)
            return "celery_redis"
        except Exception as exc:
            logger.warning(f"Celery dispatch unavailable, falling back to local thread runner: {exc}")

    def _run_bg() -> None:
        db = SessionLocal()
        try:
            execute_approved_workflow(db, workflow_id)
        except Exception as exc:
            logger.error(f"Background workflow execution failed: {exc}")
        finally:
            db.close()

    threading.Thread(target=_run_bg, daemon=True).start()
    return "local_async_worker"

