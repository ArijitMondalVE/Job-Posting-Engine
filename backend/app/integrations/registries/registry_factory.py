from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.registries.base import BaseRegistryAdapter, RegistryProviderError
from app.integrations.registries.companies_house.adapter import (
    CompaniesHouseAdapter,
    MockCompaniesHouseAdapter,
)
from app.integrations.registries.companies_house.client import CompaniesHouseClient
from app.integrations.registries.european.adapter import GermanHandelsregisterAdapter
from app.models.company import RegistrySource


def get_registry_adapter(source_code: str, settings: Settings) -> BaseRegistryAdapter:
    """Instantiate the appropriate registry adapter for a source code."""
    code = source_code.strip().lower()
    if code == "companies_house":
        if settings.COMPANIES_HOUSE_API_KEY:
            client = CompaniesHouseClient(
                api_key=settings.COMPANIES_HOUSE_API_KEY,
                base_url=settings.COMPANIES_HOUSE_BASE_URL,
                timeout_seconds=settings.REGISTRY_HTTP_TIMEOUT_SECONDS,
            )
            return CompaniesHouseAdapter(client)
        return MockCompaniesHouseAdapter()
    if code == "handelsregister_de":
        return GermanHandelsregisterAdapter()

    raise RegistryProviderError(
        f"Unsupported registry source: {source_code}",
        code="unsupported_registry",
        status_code=400,
        retryable=False,
    )


async def seed_registry_sources(db: AsyncSession, settings: Settings) -> None:
    """Idempotently seed configured commercial register sources."""
    adapters = [
        get_registry_adapter("companies_house", settings),
        get_registry_adapter("handelsregister_de", settings),
    ]
    existing = {
        s.code: s for s in (await db.execute(select(RegistrySource))).scalars().all()
    }
    for adapter in adapters:
        meta = adapter.get_source_metadata()
        if meta.code not in existing:
            db.add(
                RegistrySource(
                    code=meta.code,
                    name=meta.name,
                    country_code=meta.country_code,
                    source_type=meta.source_type,
                    base_url=meta.base_url,
                    documentation_url=meta.documentation_url,
                    is_active=True,
                    requires_api_key=meta.requires_api_key,
                    rate_limit_configuration=meta.rate_limit_configuration,
                )
            )
    await db.commit()
