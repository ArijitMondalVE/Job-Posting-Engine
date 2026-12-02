import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.registries.base import (
    BaseRegistryAdapter,
    NormalizedCompanyData,
    RegistryProviderError,
)
from app.integrations.registries.registry_factory import get_registry_adapter
from app.models.company import (
    Company,
    CompanyIdentifier,
    CompanyRegistryRecord,
    DiscoveryJob,
    RegistrySource,
)
from app.services.cache_service import cache_service

logger = logging.getLogger(__name__)


def _apply_non_null_updates(company: Company, data: NormalizedCompanyData, now: datetime) -> None:
    """Update company fields without overwriting existing valid data with None."""
    company.legal_name = data.legal_name or company.legal_name
    if data.trading_name:
        company.trading_name = data.trading_name
    if data.registered_address:
        company.registered_address = data.registered_address
    if data.postal_code:
        company.postal_code = data.postal_code
    if data.city:
        company.city = data.city
    if data.region:
        company.region = data.region
    if data.country:
        company.country = data.country
    if data.company_status:
        company.company_status = data.company_status
    if data.company_type:
        company.company_type = data.company_type
    if data.incorporation_date is not None:
        company.incorporation_date = data.incorporation_date
    if data.dissolution_date is not None:
        company.dissolution_date = data.dissolution_date
    if data.industry_code:
        company.industry_code = data.industry_code
    if data.industry_description:
        company.industry_description = data.industry_description
    if data.website:
        company.website = data.website
    if data.registry_last_updated_at is not None:
        company.registry_last_updated_at = data.registry_last_updated_at
    company.source_reference = data.source_reference or company.source_reference
    company.last_checked_at = now


class CompanyDiscoveryService:
    """Central service for searching, normalizing, deduplicating, and saving companies."""

    async def upsert_company(
        self,
        db: AsyncSession,
        *,
        source: RegistrySource,
        data: NormalizedCompanyData,
    ) -> tuple[Company, bool]:
        """Insert or non-destructively update a company using deterministic identity."""
        now = datetime.now(UTC)
        country_code = data.country_code.upper()
        reg_number = data.registration_number.strip()

        existing = (
            await db.execute(
                select(Company).where(
                    Company.country_code == country_code,
                    Company.source_id == source.id,
                    Company.registration_number == reg_number,
                )
            )
        ).scalar_one_or_none()

        created = False
        if existing is None:
            company = Company(
                legal_name=data.legal_name,
                trading_name=data.trading_name,
                registration_number=reg_number,
                country_code=country_code,
                registered_address=data.registered_address,
                postal_code=data.postal_code,
                city=data.city,
                region=data.region,
                country=data.country,
                company_status=data.company_status,
                company_type=data.company_type,
                incorporation_date=data.incorporation_date,
                dissolution_date=data.dissolution_date,
                industry_code=data.industry_code,
                industry_description=data.industry_description,
                website=data.website,
                source_id=source.id,
                source_reference=data.source_reference,
                registry_last_updated_at=data.registry_last_updated_at,
                last_checked_at=now,
            )
            db.add(company)
            await db.flush()
            db.add(
                CompanyIdentifier(
                    company_id=company.id,
                    identifier_type=data.identifier_type,
                    identifier_value=reg_number,
                    country_code=country_code,
                    source_id=source.id,
                )
            )
            created = True
        else:
            company = existing
            _apply_non_null_updates(company, data, now)

        db.add(
            CompanyRegistryRecord(
                company_id=company.id,
                source_id=source.id,
                source_reference=data.source_reference,
                retrieved_at=now,
                source_updated_at=data.registry_last_updated_at,
                normalized_data=data.model_dump(mode="json"),
                source_payload_hash=data.payload_hash or "unknown",
            )
        )
        return company, created

    async def execute_discovery_job(
        self,
        db: AsyncSession,
        *,
        job: DiscoveryJob,
        source: RegistrySource,
        adapter: BaseRegistryAdapter,
        page: int = 1,
        page_size: int = 20,
    ) -> DiscoveryJob:
        """Execute a discovery job and persist normalized company records."""
        job.status = "RUNNING"
        job.started_at = datetime.now(UTC)
        await db.flush()

        imported = 0
        updated = 0
        failed = 0
        errors: list[str] = []

        try:
            result = await adapter.search_companies(
                job.search_query,
                country_code=job.country_code,
                page=page,
                page_size=page_size,
                correlation_id=str(job.id),
            )
            job.total_results = result.total_results

            for item in result.items:
                try:
                    _, created = await self.upsert_company(db, source=source, data=item)
                    if created:
                        imported += 1
                    else:
                        updated += 1
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    errors.append(f"{item.registration_number}: {exc}")

            job.imported_count = imported
            job.updated_count = updated
            job.failed_count = failed
            job.status = "PARTIALLY_COMPLETED" if failed > 0 and (imported + updated) > 0 else (
                "FAILED" if failed > 0 and (imported + updated) == 0 else "COMPLETED"
            )
            if errors:
                job.error_summary = "; ".join(errors[:5])
        except RegistryProviderError as exc:
            job.status = "FAILED"
            job.failed_count += 1
            job.error_summary = f"[{exc.code}] {exc.message}"
            logger.warning("Discovery job %s failed: %s", job.id, job.error_summary)
        finally:
            job.completed_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(job)
            await cache_service.invalidate_company_caches()

        return job

    async def refresh_company(
        self,
        db: AsyncSession,
        *,
        company: Company,
        settings: Settings,
        adapter: BaseRegistryAdapter | None = None,
    ) -> Company:
        """Refresh a single company from its commercial register source."""
        source = (
            await db.execute(select(RegistrySource).where(RegistrySource.id == company.source_id))
        ).scalar_one()
        resolved_adapter = adapter or get_registry_adapter(source.code, settings)
        details = await resolved_adapter.get_company_details(
            company.registration_number,
            correlation_id=str(uuid.uuid4()),
        )
        updated_company, _ = await self.upsert_company(db, source=source, data=details)
        await db.commit()
        await db.refresh(updated_company)
        await cache_service.invalidate_company_caches(str(updated_company.id))
        return updated_company


company_discovery_service = CompanyDiscoveryService()
