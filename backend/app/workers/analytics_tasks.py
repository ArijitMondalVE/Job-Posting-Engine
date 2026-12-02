"""Celery background tasks for analytics snapshots, operational alerts, and scheduled reports."""

from __future__ import annotations

import asyncio

from app.analytics.alerts.alert_service import evaluate_operational_alerts
from app.analytics.monitoring.system_health_service import evaluate_system_health
from app.analytics.reports.report_service import process_due_scheduled_reports
from app.database.session import AsyncSessionLocal
from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.analytics_tasks.evaluate_system_health_task")
def evaluate_system_health_task() -> dict:
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            return await evaluate_system_health(db)

    return asyncio.run(_run())


@celery_app.task(name="app.workers.analytics_tasks.evaluate_operational_alerts_task")
def evaluate_operational_alerts_task() -> dict:
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            ids = await evaluate_operational_alerts(db)
            return {"alert_count": len(ids), "alert_ids": ids}

    return asyncio.run(_run())


@celery_app.task(name="app.workers.analytics_tasks.process_scheduled_reports_task")
def process_scheduled_reports_task() -> dict:
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            ids = await process_due_scheduled_reports(db)
            return {"generated_count": len(ids), "report_ids": ids}

    return asyncio.run(_run())
