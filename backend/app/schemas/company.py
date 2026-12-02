import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator


class RegistrySourceResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    country_code: str
    source_type: str
    base_url: str
    documentation_url: str
    is_active: bool
    requires_api_key: bool


class DiscoverCompaniesRequest(BaseModel):
    country_code: str = Field(min_length=2, max_length=2)
    registry_source: str = Field(min_length=2, max_length=64)
    search_query: str = Field(min_length=1, max_length=300)
    page: int = Field(default=1, ge=1, le=50)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("country_code")
    @classmethod
    def normalize_country(cls, v: str) -> str:
        return v.strip().upper()


class DiscoveryJobResponse(BaseModel):
    id: uuid.UUID
    requested_by_user_id: uuid.UUID | None
    registry_source_id: uuid.UUID
    registry_source_code: str
    search_query: str
    country_code: str
    status: str
    total_results: int
    imported_count: int
    updated_count: int
    skipped_count: int
    failed_count: int
    error_summary: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class CompanyIdentifierResponse(BaseModel):
    id: uuid.UUID
    identifier_type: str
    identifier_value: str
    country_code: str


class CompanyProvenanceResponse(BaseModel):
    id: uuid.UUID
    source_reference: str
    retrieved_at: datetime
    source_updated_at: datetime | None = None
    source_payload_hash: str


class CompanySummaryResponse(BaseModel):
    id: uuid.UUID
    legal_name: str
    trading_name: str | None = None
    registration_number: str
    country_code: str
    company_status: str
    company_type: str | None = None
    incorporation_date: date | None = None
    source_code: str
    source_name: str
    lifecycle_status: str = "DISCOVERED"
    last_checked_at: datetime | None = None
    created_at: datetime


class CompanyDetailResponse(CompanySummaryResponse):
    registered_address: str | None = None
    postal_code: str | None = None
    city: str | None = None
    region: str | None = None
    country: str | None = None
    dissolution_date: date | None = None
    industry_code: str | None = None
    industry_description: str | None = None
    website: str | None = None
    source_reference: str
    registry_last_updated_at: datetime | None = None
    identifiers: list[CompanyIdentifierResponse] = []
    provenance_records: list[CompanyProvenanceResponse] = []


class CompanyListResponse(BaseModel):
    items: list[CompanySummaryResponse]
    total: int
    page: int
    page_size: int


class CountryCount(BaseModel):
    country_code: str
    count: int


class CompanyOverviewResponse(BaseModel):
    total_companies: int
    active_companies: int
    inactive_companies: int
    by_country: list[CountryCount]
    lifecycle_counts: dict[str, int] = {}
    running_discovery_jobs: int
    recent_discoveries: list[DiscoveryJobResponse]
