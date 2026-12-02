import httpx
import pytest

from app.integrations.registries.base import BaseRegistryAdapter, RegistryProviderError
from app.integrations.registries.companies_house.adapter import (
    CompaniesHouseAdapter,
    MockCompaniesHouseAdapter,
)
from app.integrations.registries.companies_house.client import CompaniesHouseClient
from app.integrations.registries.european.adapter import GermanHandelsregisterAdapter
from app.services.cache_service import CacheService


def test_adapters_implement_interface() -> None:
    assert issubclass(CompaniesHouseAdapter, BaseRegistryAdapter)
    assert issubclass(MockCompaniesHouseAdapter, BaseRegistryAdapter)
    assert issubclass(GermanHandelsregisterAdapter, BaseRegistryAdapter)


def test_companies_house_normalization_and_missing_optional_fields() -> None:
    adapter = MockCompaniesHouseAdapter()
    normalized = adapter.normalize_company(
        {
            "company_number": "00123456",
            "company_name": "MINIMAL CO LTD",
            "company_status": "active",
        }
    )
    assert normalized.registration_number == "00123456"
    assert normalized.country_code == "GB"
    assert normalized.legal_name == "MINIMAL CO LTD"
    assert normalized.incorporation_date is None
    assert normalized.website is None


def test_invalid_provider_response_raises() -> None:
    adapter = MockCompaniesHouseAdapter()
    with pytest.raises(RegistryProviderError) as exc_info:
        adapter.validate_response({"unexpected": "shape"})
    assert exc_info.value.code == "invalid_response"


@pytest.mark.parametrize(
    ("http_status", "expected_code", "expected_retryable"),
    [
        (400, "bad_request", False),
        (401, "unauthorized", False),
        (403, "forbidden", False),
        (404, "not_found", False),
        (429, "rate_limited", True),
        (503, "provider_unavailable", True),
    ],
)
async def test_companies_house_error_mapping_and_retry_classification(
    http_status: int, expected_code: str, expected_retryable: bool
) -> None:
    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(http_status, json={"error": "test"})

    client = CompaniesHouseClient(
        api_key="test-key",
        max_retries=1,
        transport=httpx.MockTransport(_handler),
    )
    with pytest.raises(RegistryProviderError) as exc_info:
        await client.search_companies("acme")
    assert exc_info.value.code == expected_code
    assert exc_info.value.retryable is expected_retryable


async def test_companies_house_timeout_mapped_as_retryable() -> None:
    def _handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    client = CompaniesHouseClient(
        api_key="test-key",
        max_retries=1,
        transport=httpx.MockTransport(_handler),
    )
    with pytest.raises(RegistryProviderError) as exc_info:
        await client.search_companies("acme")
    assert exc_info.value.code == "timeout"
    assert exc_info.value.retryable is True


def test_cache_key_generation_includes_scope() -> None:
    k1 = CacheService.company_search_key(
        scope="global",
        country_code="GB",
        source_code="companies_house",
        query="Albacore",
        page=1,
        page_size=20,
    )
    k2 = CacheService.company_search_key(
        scope="user:123",
        country_code="GB",
        source_code="companies_house",
        query="Albacore",
        page=1,
        page_size=20,
    )
    assert k1 != k2
    assert k1.startswith("company:search:global:")
