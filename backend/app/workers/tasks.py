from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.ping")
def ping() -> dict[str, str]:
    """Basic connectivity test task for Celery workers."""
    return {"status": "pong"}
