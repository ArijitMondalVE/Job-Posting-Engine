import asyncio
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.integrations.registries.base import RegistryProviderError
from app.integrations.registries.registry_factory import get_registry_adapter
from app.models.company import Company, DiscoveryJob, RegistrySource
from app.services.company_discovery_service import company_discovery_service
from app.workers.celery_app import celery_app


async def _run_discovery_async(job_id: uuid.UUID, page: int, page_size: int) -> dict[str, object]:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(DiscoveryJob).where(DiscoveryJob.id == job_id))
        ).scalar_one_or_none()
        if job is None or job.status == "CANCELLED":
            return {"status": "skipped", "job_id": str(job_id)}

        source = (
            await db.execute(
                select(RegistrySource).where(RegistrySource.id == job.registry_source_id)
            )
        ).scalar_one()
        adapter = get_registry_adapter(source.code, settings)
        completed = await company_discovery_service.execute_discovery_job(
            db, job=job, source=source, adapter=adapter, page=page, page_size=page_size
        )
        return {
            "job_id": str(completed.id),
            "status": completed.status,
            "imported_count": completed.imported_count,
            "updated_count": completed.updated_count,
        }


async def _run_refresh_async(company_id: uuid.UUID) -> dict[str, str]:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        company = (
            await db.execute(select(Company).where(Company.id == company_id))
        ).scalar_one_or_none()
        if company is None:
            return {"status": "not_found", "company_id": str(company_id)}
        await company_discovery_service.refresh_company(db, company=company, settings=settings)
        return {"status": "refreshed", "company_id": str(company_id)}


@celery_app.task(
    name="app.workers.company_tasks.discover_companies_task",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
)
def discover_companies_task(
    self, discovery_job_id: str, page: int = 1, page_size: int = 20
) -> dict[str, object]:
    """Execute a company discovery job asynchronously in Celery."""
    try:
        return asyncio.run(_run_discovery_async(uuid.UUID(discovery_job_id), page, page_size))
    except RegistryProviderError as exc:
        if exc.retryable:
            raise self.retry(exc=exc, countdown=2**self.request.retries * 5) from exc
        raise


@celery_app.task(
    name="app.workers.company_tasks.refresh_company_task",
    bind=True,
    max_retries=3,
    default_retry_delay=10,
)
def refresh_company_task(self, company_id: str) -> dict[str, str]:
    """Refresh an existing company's registry record asynchronously in Celery."""
    try:
        return asyncio.run(_run_refresh_async(uuid.UUID(company_id)))
    except RegistryProviderError as exc:
        if exc.retryable:
            raise self.retry(exc=exc, countdown=2**self.request.retries * 5) from exc
        raise
