import asyncio
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.models.company import Company
from app.services.indeed_service import indeed_service
from app.workers.celery_app import celery_app


async def _reconcile_async(company_id: uuid.UUID, actor_id: uuid.UUID) -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one()
        ev = await indeed_service.reconcile_company_sync(
            db, company=company, actor_user_id=actor_id
        )
        return {"event_id": str(ev.id), "status": ev.event_status}


async def _partner_health_async(actor_id: uuid.UUID) -> dict[str, object]:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        return await indeed_service.run_partner_health_check(
            db, settings=settings, actor_user_id=actor_id
        )


@celery_app.task(name="app.workers.indeed_tasks.reconcile_indeed_sync_task")
def reconcile_indeed_sync_task(company_id: str, actor_id: str) -> dict[str, str]:
    """Run Indeed sync reconciliation on the dedicated indeed_sync queue."""
    return asyncio.run(_reconcile_async(uuid.UUID(company_id), uuid.UUID(actor_id)))


@celery_app.task(name="app.workers.indeed_tasks.partner_health_check_task")
def partner_health_check_task(actor_id: str) -> dict[str, object]:
    """Run Indeed partner health check on the dedicated indeed_sync queue."""
    return asyncio.run(_partner_health_async(uuid.UUID(actor_id)))
