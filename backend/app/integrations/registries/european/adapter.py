import hashlib
import json
from datetime import date
from typing import Any, ClassVar

from app.integrations.registries.base import (
    BaseRegistryAdapter,
    NormalizedCompanyData,
    RegistryProviderError,
    RegistrySearchResult,
    RegistrySourceMetadata,
)


class GermanHandelsregisterAdapter(BaseRegistryAdapter):
    """
    Interface & mock adapter for the German Handelsregister / Unternehmensregister (DE).

    Commercial API/bulk access requires formal registration, legal-use approval, and
    per-retrieval fees under German register regulations. Live API integration is not
    claimed operational in Phase 3.
    """

    _SAMPLE_RECORDS: ClassVar[list[dict[str, Any]]] = [
        {
            "register_number": "HRB 210456",
            "legal_name": "Rheinland Softwaretechnik GmbH",
            "status": "active",
            "legal_form": "GmbH",
            "city": "Berlin",
            "postal_code": "10117",
            "address": "Friedrichstrasse 95, 10117 Berlin, Germany",
            "incorporation_date": "2019-06-15",
        }
    ]

    def get_source_metadata(self) -> RegistrySourceMetadata:
        return RegistrySourceMetadata(
            code="handelsregister_de",
            name="German Handelsregister (Interface / Mock)",
            country_code="DE",
            source_type="official_register_mock",
            base_url="https://www.handelsregister.de",
            documentation_url="https://www.handelsregister.de/rp_web/welcome.xhtml",
            requires_api_key=True,
            is_live_operational=False,
            rate_limit_configuration={"note": "Requires formal portal/API subscription"},
        )

    def validate_response(self, raw_data: dict[str, Any]) -> None:
        if not isinstance(raw_data, dict) or "register_number" not in raw_data:
            raise RegistryProviderError(
                "Invalid Handelsregister payload",
                code="invalid_response",
                status_code=502,
            )

    def normalize_company(self, raw_data: dict[str, Any]) -> NormalizedCompanyData:
        self.validate_response(raw_data)
        reg_num = str(raw_data["register_number"]).strip()
        inc_raw = raw_data.get("incorporation_date")
        inc_date = date.fromisoformat(inc_raw) if inc_raw else None
        digest = hashlib.sha256(
            json.dumps(raw_data, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return NormalizedCompanyData(
            legal_name=str(raw_data["legal_name"]).strip(),
            registration_number=reg_num,
            country_code="DE",
            registered_address=raw_data.get("address"),
            postal_code=raw_data.get("postal_code"),
            city=raw_data.get("city"),
            country="Germany",
            company_status=str(raw_data.get("status", "unknown")).lower(),
            company_type=raw_data.get("legal_form"),
            incorporation_date=inc_date,
            source_reference=f"DE:{reg_num}",
            identifier_type="de_handelsregister_number",
            payload_hash=digest,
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
        q = query.strip().lower()
        matches = [
            self.normalize_company(r)
            for r in self._SAMPLE_RECORDS
            if q in r["legal_name"].lower() or q in r["register_number"].lower()
        ]
        return RegistrySearchResult(
            items=matches,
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
        reg = registration_number.strip().lower()
        for r in self._SAMPLE_RECORDS:
            if r["register_number"].lower() == reg:
                return self.normalize_company(r)
        raise RegistryProviderError(
            "Company not found in German Handelsregister mock dataset",
            code="not_found",
            status_code=404,
            retryable=False,
        )
