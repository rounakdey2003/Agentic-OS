from celery import Celery
from app.core.config import settings
from app.core.database import SessionLocal
from app.orchestration.engine import execute_approved_workflow

celery_app = Celery(
    "agentic_os",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)


@celery_app.task(name="agentic_os.execute_workflow", bind=True, max_retries=2)
def execute_workflow_task(self, workflow_id: str) -> dict[str, str]:
    db = SessionLocal()
    try:
        wf = execute_approved_workflow(db, workflow_id)
        return {"workflow_id": wf.id, "status": wf.status}
    finally:
        db.close()

