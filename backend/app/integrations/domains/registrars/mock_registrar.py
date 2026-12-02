from datetime import UTC, datetime, timedelta

from app.integrations.domains.base import BaseRegistrarAdapter
from app.integrations.domains.schemas import ProviderMetadata, RegistrarDomainInfo


class MockRegistrarAdapter(BaseRegistrarAdapter):
    """Mock registrar adapter (domain purchasing is deferred to explicit paid workflows)."""

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_type="REGISTRAR",
            code="mock_registrar",
            name="Mock Domain Registrar (Interface / Test)",
            is_live_operational=False,
            requires_credentials=False,
            notes="Read-only mock registrar metadata; domain purchasing is not enabled.",
        )

    async def check_domain_availability(self, domain_name: str) -> dict[str, object]:
        return {"domain_name": domain_name, "available": False, "purchasing_enabled": False}

    async def get_domain_details(self, domain_name: str) -> RegistrarDomainInfo:
        now = datetime.now(UTC)
        return RegistrarDomainInfo(
            domain_name=domain_name,
            registrar_reference=f"reg_{domain_name}",
            status="active",
            registered_at=now - timedelta(days=365),
            expires_at=now + timedelta(days=365),
        )
