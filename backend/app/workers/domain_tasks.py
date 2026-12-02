import asyncio
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.integrations.domains.exceptions import DomainProviderError
from app.models.company import Company
from app.models.domain import DNSChangePlan, Domain
from app.services.dns_service import dns_service
from app.workers.celery_app import celery_app


async def _execute_dns_plan_async(
    company_id: uuid.UUID, domain_id: uuid.UUID, plan_id: uuid.UUID, actor_id: uuid.UUID
) -> dict[str, str]:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one()
        domain = (await db.execute(select(Domain).where(Domain.id == domain_id))).scalar_one()
        plan = (
            await db.execute(select(DNSChangePlan).where(DNSChangePlan.id == plan_id))
        ).scalar_one()
        updated = await dns_service.execute_change_plan(
            db,
            company=company,
            domain=domain,
            plan=plan,
            settings=settings,
            actor_user_id=actor_id,
        )
        return {"plan_reference": updated.plan_reference, "status": updated.change_status}


@celery_app.task(
    name="app.workers.domain_tasks.execute_dns_plan_task",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
)
def execute_dns_plan_task(
    self, company_id: str, domain_id: str, plan_id: str, actor_id: str
) -> dict[str, str]:
    """Execute an approved DNS change plan asynchronously with transient retry."""
    try:
        return asyncio.run(
            _execute_dns_plan_async(
                uuid.UUID(company_id),
                uuid.UUID(domain_id),
                uuid.UUID(plan_id),
                uuid.UUID(actor_id),
            )
        )
    except DomainProviderError as exc:
        if exc.retryable:
            raise self.retry(exc=exc, countdown=2**self.request.retries * 5) from exc
        raise
