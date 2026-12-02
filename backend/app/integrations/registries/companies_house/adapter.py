import hashlib
import json
from datetime import date
from typing import Any, ClassVar

from pydantic import ValidationError

from app.integrations.registries.base import (
    BaseRegistryAdapter,
    NormalizedCompanyData,
    RegistryProviderError,
    RegistrySearchResult,
    RegistrySourceMetadata,
)
from app.integrations.registries.companies_house.client import CompaniesHouseClient
from app.integrations.registries.companies_house.schemas import (
    CompaniesHouseAddress,
    CompaniesHouseProfileResponse,
    CompaniesHouseSearchResponse,
)


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _hash_payload(data: dict[str, Any]) -> str:
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _format_address(addr: CompaniesHouseAddress | None, snippet: str | None = None) -> str | None:
    if addr is None:
        return snippet
    parts = [
        p
        for p in [
            addr.address_line_1,
            addr.address_line_2,
            addr.locality,
            addr.region,
            addr.postal_code,
            addr.country,
        ]
        if p
    ]
    return ", ".join(parts) if parts else snippet


class CompaniesHouseAdapter(BaseRegistryAdapter):
    """Adapter for the official UK Companies House REST API."""

    def __init__(self, client: CompaniesHouseClient) -> None:
        self._client = client

    def get_source_metadata(self) -> RegistrySourceMetadata:
        return RegistrySourceMetadata(
            code="companies_house",
            name="UK Companies House",
            country_code="GB",
            source_type="government_api",
            base_url="https://api.company-information.service.gov.uk",
            documentation_url="https://developer.company-information.service.gov.uk/",
            requires_api_key=True,
            is_live_operational=True,
            rate_limit_configuration={"requests_per_5_minutes": 600},
        )

    def validate_response(self, raw_data: dict[str, Any]) -> None:
        if not isinstance(raw_data, dict):
            raise RegistryProviderError(
                "Invalid Companies House payload type",
                code="invalid_response",
                status_code=502,
            )
        if "items" in raw_data:
            try:
                CompaniesHouseSearchResponse.model_validate(raw_data)
            except ValidationError as exc:
                raise RegistryProviderError(
                    "Invalid Companies House search response schema",
                    code="invalid_response",
                    status_code=502,
                ) from exc
        elif "company_number" in raw_data and "company_name" in raw_data:
            try:
                CompaniesHouseProfileResponse.model_validate(raw_data)
            except ValidationError as exc:
                raise RegistryProviderError(
                    "Invalid Companies House profile response schema",
                    code="invalid_response",
                    status_code=502,
                ) from exc
        else:
            raise RegistryProviderError(
                "Unrecognized Companies House response structure",
                code="invalid_response",
                status_code=502,
            )

    def normalize_company(self, raw_data: dict[str, Any]) -> NormalizedCompanyData:
        if "company_name" in raw_data:
            profile = CompaniesHouseProfileResponse.model_validate(raw_data)
            addr = profile.registered_office_address
            return NormalizedCompanyData(
                legal_name=profile.company_name.strip(),
                registration_number=profile.company_number.strip(),
                country_code="GB",
                registered_address=_format_address(addr),
                postal_code=addr.postal_code if addr else None,
                city=addr.locality if addr else None,
                region=addr.region if addr else None,
                country=(addr.country if addr and addr.country else "United Kingdom"),
                company_status=profile.company_status.lower(),
                company_type=profile.type,
                incorporation_date=_parse_iso_date(profile.date_of_creation),
                dissolution_date=_parse_iso_date(profile.date_of_cessation),
                industry_code=profile.sic_codes[0] if profile.sic_codes else None,
                source_reference=f"/company/{profile.company_number.strip()}",
                identifier_type="uk_companies_house_number",
                payload_hash=_hash_payload(raw_data),
            )

        item = raw_data
        addr_obj = (
            CompaniesHouseAddress.model_validate(item["address"])
            if item.get("address")
            else None
        )
        reg_num = str(item["company_number"]).strip()
        return NormalizedCompanyData(
            legal_name=str(item["title"]).strip(),
            registration_number=reg_num,
            country_code="GB",
            registered_address=_format_address(addr_obj, item.get("address_snippet")),
            postal_code=addr_obj.postal_code if addr_obj else None,
            city=addr_obj.locality if addr_obj else None,
            region=addr_obj.region if addr_obj else None,
            country=(addr_obj.country if addr_obj and addr_obj.country else "United Kingdom"),
            company_status=str(item.get("company_status", "unknown")).lower(),
            company_type=item.get("company_type"),
            incorporation_date=_parse_iso_date(item.get("date_of_creation")),
            dissolution_date=_parse_iso_date(item.get("date_of_cessation")),
            source_reference=f"/company/{reg_num}",
            identifier_type="uk_companies_house_number",
            payload_hash=_hash_payload(item),
        )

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
        start_index = max(page - 1, 0) * page_size
        raw = await self._client.search_companies(
            query,
            items_per_page=page_size,
            start_index=start_index,
            correlation_id=correlation_id,
        )
        self.validate_response(raw)
        items = [self.normalize_company(item) for item in raw.get("items", [])]
        if status:
            target = status.strip().lower()
            items = [i for i in items if i.company_status == target]
        return RegistrySearchResult(
            items=items,
            total_results=int(raw.get("total_results", len(items))),
            page=page,
            page_size=page_size,
        )

    async def get_company_details(
        self,
        registration_number: str,
        *,
        correlation_id: str | None = None,
    ) -> NormalizedCompanyData:
        raw = await self._client.get_company_profile(
            registration_number, correlation_id=correlation_id
        )
        self.validate_response(raw)
        return self.normalize_company(raw)


class MockCompaniesHouseAdapter(CompaniesHouseAdapter):
    """Deterministic mock adapter used when COMPANIES_HOUSE_API_KEY is not configured."""

    _SAMPLE_PROFILES: ClassVar[list[dict[str, Any]]] = [
        {
            "company_number": "01234567",
            "company_name": "ALBACORE TECHNOLOGY LTD",
            "company_status": "active",
            "type": "ltd",
            "date_of_creation": "2018-04-12",
            "registered_office_address": {
                "address_line_1": "10 Finsbury Square",
                "locality": "London",
                "postal_code": "EC2A 1AF",
                "country": "United Kingdom",
            },
            "sic_codes": ["62020"],
        },
        {
            "company_number": "09876543",
            "company_name": "NORTHSTAR CLOUD SYSTEMS LIMITED",
            "company_status": "active",
            "type": "ltd",
            "date_of_creation": "2020-09-01",
            "registered_office_address": {
                "address_line_1": "42 Deansgate",
                "locality": "Manchester",
                "postal_code": "M3 2BA",
                "country": "United Kingdom",
            },
            "sic_codes": ["62090"],
        },
    ]

    def __init__(self) -> None:
        super().__init__(CompaniesHouseClient(api_key=""))

    def get_source_metadata(self) -> RegistrySourceMetadata:
        meta = super().get_source_metadata()
        meta.is_live_operational = False
        return meta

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
        q = query.strip().lower()
        matches = [
            self.normalize_company(p)
            for p in self._SAMPLE_PROFILES
            if q in p["company_name"].lower() or q in p["company_number"].lower()
        ]
        if status:
            target = status.strip().lower()
            matches = [m for m in matches if m.company_status == target]
        start = max(page - 1, 0) * page_size
        return RegistrySearchResult(
            items=matches[start : start + page_size],
            total_results=len(matches),
            page=page,
            page_size=page_size,
        )

    async def get_company_details(
        self,
        registration_number: str,
        *,
        correlation_id: str | None = None,
    ) -> NormalizedCompanyData:
        reg = registration_number.strip()
        for p in self._SAMPLE_PROFILES:
            if p["company_number"] == reg:
                return self.normalize_company(p)
        raise RegistryProviderError(
            "Company not found in mock Companies House dataset",
            code="not_found",
            status_code=404,
            retryable=False,
        )
