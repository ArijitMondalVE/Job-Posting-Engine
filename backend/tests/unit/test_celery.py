from app.workers.celery_app import celery_app
from app.workers.tasks import ping


def test_celery_queues_configured() -> None:
    queue_names = {q.name for q in celery_app.conf.task_queues}
    expected = {
        "company_discovery",
        "company_verification",
        "domain_provisioning",
        "ai_generation",
        "job_publishing",
        "job_synchronization",
        "notifications",
    }
    assert expected.issubset(queue_names)


def test_ping_task_runs_synchronously() -> None:
    result = ping.apply().get()
    assert result == {"status": "pong"}
