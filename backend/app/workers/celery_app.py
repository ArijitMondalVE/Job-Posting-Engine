from celery import Celery
from kombu import Queue

from app.core.config import get_settings

settings = get_settings()

TASK_QUEUES = (
    Queue("company_discovery"),
    Queue("company_verification"),
    Queue("domain_provisioning"),
    Queue("indeed_sync"),
    Queue("ai_generation"),
    Queue("job_generation"),
    Queue("job_modification"),
    Queue("job_publishing"),
    Queue("job_synchronization"),
    Queue("notifications"),
    Queue("orchestration"),
    Queue("orchestration_events"),
    Queue("orchestration_scheduled"),
    Queue("orchestration_recovery"),
)

celery_app = Celery(
    "automated_job_engine",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.tasks",
        "app.workers.company_tasks",
        "app.workers.onboarding_tasks",
        "app.workers.domain_tasks",
        "app.workers.indeed_tasks",
        "app.workers.job_generation_tasks",
        "app.workers.job_modification_tasks",
        "app.workers.publishing_tasks",
        "app.workers.orchestration_tasks",
        "app.workers.analytics_tasks",
    ],
)

celery_app.conf.update(
    task_queues=TASK_QUEUES,
    task_default_queue="notifications",
    task_routes={
        "app.workers.tasks.ping": {"queue": "notifications"},
        "app.workers.company_tasks.discover_companies_task": {"queue": "company_discovery"},
        "app.workers.company_tasks.refresh_company_task": {"queue": "company_discovery"},
        "app.workers.onboarding_tasks.check_expiries_task": {"queue": "company_verification"},
        "app.workers.domain_tasks.execute_dns_plan_task": {"queue": "domain_provisioning"},
        "app.workers.indeed_tasks.reconcile_indeed_sync_task": {"queue": "indeed_sync"},
        "app.workers.indeed_tasks.partner_health_check_task": {"queue": "indeed_sync"},
        "app.workers.job_generation_tasks.generate_job_task": {"queue": "job_generation"},
        "app.workers.job_modification_tasks.generate_modification_proposal": {"queue": "job_modification"},
        "app.workers.job_modification_tasks.evaluate_remote_eligibility_task": {"queue": "job_modification"},
        "app.workers.publishing_tasks.execute_publishing_task": {"queue": "job_publishing"},
        "app.workers.publishing_tasks.reconcile_publishing_task": {"queue": "job_publishing"},
        "app.workers.publishing_tasks.expire_job_task": {"queue": "job_publishing"},
        "app.workers.orchestration_tasks.execute_workflow": {"queue": "orchestration"},
        "app.workers.orchestration_tasks.dispatch_pending_events": {"queue": "orchestration_events"},
        "app.workers.orchestration_tasks.dispatch_due_schedules_task": {"queue": "orchestration_scheduled"},
        "app.workers.orchestration_tasks.recover_stuck_executions": {"queue": "orchestration_recovery"},
        "app.workers.analytics_tasks.evaluate_system_health_task": {"queue": "notifications"},
        "app.workers.analytics_tasks.evaluate_operational_alerts_task": {"queue": "notifications"},
        "app.workers.analytics_tasks.process_scheduled_reports_task": {"queue": "orchestration_scheduled"},
    },
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    task_soft_time_limit=300,
    task_time_limit=360,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
)
