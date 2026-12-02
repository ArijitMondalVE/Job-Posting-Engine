from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class RegistryProviderError(Exception):
    """Structured error raised by commercial register adapters."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        status_code: int = 502,
        retryable: bool = False,
    ) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(message)


class RegistrySourceMetadata(BaseModel):
    """Metadata describing a commercial register source."""

    code: str
    name: str
    country_code: str
    source_type: str
    base_url: str
    documentation_url: str
    requires_api_key: bool
    is_live_operational: bool
    rate_limit_configuration: dict[str, Any] = Field(default_factory=dict)


class NormalizedCompanyData(BaseModel):
    """Common normalized company representation across all registries."""

    legal_name: str
    trading_name: str | None = None
    registration_number: str
    country_code: str
    registered_address: str | None = None
    postal_code: str | None = None
    city: str | None = None
    region: str | None = None
    country: str | None = None
    company_status: str
    company_type: str | None = None
    incorporation_date: date | None = None
    dissolution_date: date | None = None
    industry_code: str | None = None
    industry_description: str | None = None
    website: str | None = None
    source_reference: str
    registry_last_updated_at: datetime | None = None
    identifier_type: str = "registration_number"
    payload_hash: str = ""


class RegistrySearchResult(BaseModel):
    """Paginated search result returned by a registry adapter."""

    items: list[NormalizedCompanyData]
    total_results: int
    page: int
    page_size: int


class BaseRegistryAdapter(ABC):
    """Abstract interface for all commercial register integrations."""

    @abstractmethod
    async def search_companies(
        self,
        query: str,
        *,
        country_code: str | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
        correlation_id: str | None = None,
    ) -> RegistrySearchResult:
        """Search for companies matching query and optional filters."""

    @abstractmethod
    async def get_company_details(
        self,
        registration_number: str,
        *,
        correlation_id: str | None = None,
    ) -> NormalizedCompanyData:
        """Retrieve full normalized details for a single company."""

    @abstractmethod
    def normalize_company(self, raw_data: dict[str, Any]) -> NormalizedCompanyData:
        """Normalize a raw provider payload into NormalizedCompanyData."""

    @abstractmethod
    def validate_response(self, raw_data: dict[str, Any]) -> None:
        """Validate provider response shape; raise RegistryProviderError if invalid."""

    @abstractmethod
    def get_source_metadata(self) -> RegistrySourceMetadata:
        """Return metadata for this registry source."""
