from app.core.config import Settings
from app.integrations.domains.base import (
    BaseDNSProviderAdapter,
    BaseEmailProviderAdapter,
    BaseRegistrarAdapter,
)
from app.integrations.domains.dns.cloudflare_adapter import (
    CloudflareDNSAdapter,
    mock_dns_adapter,
)
from app.integrations.domains.email.mock_email_provider import MockEmailProviderAdapter
from app.integrations.domains.exceptions import DomainProviderError
from app.integrations.domains.registrars.mock_registrar import MockRegistrarAdapter
from app.integrations.domains.schemas import ProviderMetadata


def get_registrar_adapter(code: str = "mock_registrar") -> BaseRegistrarAdapter:
    if code in {"mock", "mock_registrar"}:
        return MockRegistrarAdapter()
    raise DomainProviderError(f"Unsupported registrar provider: {code}", status_code=400)


def get_dns_adapter(code: str, settings: Settings) -> BaseDNSProviderAdapter:
    normalized = code.strip().lower()
    if normalized == "cloudflare":
        if settings.CLOUDFLARE_API_TOKEN:
            return CloudflareDNSAdapter()
        return mock_dns_adapter
    if normalized in {"mock", "mock_dns"}:
        return mock_dns_adapter
    raise DomainProviderError(f"Unsupported DNS provider: {code}", status_code=400)


def get_email_adapter(code: str = "mock_email") -> BaseEmailProviderAdapter:
    if code in {"mock", "mock_email"}:
        return MockEmailProviderAdapter()
    raise DomainProviderError(f"Unsupported email provider: {code}", status_code=400)


def list_available_domain_providers(settings: Settings) -> list[ProviderMetadata]:
    return [
        MockRegistrarAdapter().get_provider_metadata(),
        CloudflareDNSAdapter().get_provider_metadata()
        if settings.CLOUDFLARE_API_TOKEN
        else mock_dns_adapter.get_provider_metadata(),
    ]


def list_available_email_providers() -> list[ProviderMetadata]:
    return [MockEmailProviderAdapter().get_provider_metadata()]
