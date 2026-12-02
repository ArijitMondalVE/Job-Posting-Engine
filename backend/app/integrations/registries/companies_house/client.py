import asyncio
import base64
import logging
import uuid
from typing import Any

import httpx

from app.integrations.registries.base import RegistryProviderError

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}


class CompaniesHouseClient:
    """Async HTTP client for the official UK Companies House REST API."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.company-information.service.gov.uk",
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._transport = transport

    def _auth_header(self) -> str:
        token = base64.b64encode(f"{self._api_key}:".encode("ascii")).decode("ascii")
        return f"Basic {token}"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        if not self._api_key:
            raise RegistryProviderError(
                "COMPANIES_HOUSE_API_KEY is not configured",
                code="missing_credentials",
                status_code=503,
                retryable=False,
            )

        req_id = correlation_id or str(uuid.uuid4())
        headers = {
            "Authorization": self._auth_header(),
            "Accept": "application/json",
            "X-Correlation-ID": req_id,
        }

        last_error: RegistryProviderError | None = None
        async with httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=self._transport,
        ) as client:
            for attempt in range(self._max_retries):
                try:
                    response = await client.request(method, path, params=params, headers=headers)
                except httpx.TimeoutException as exc:
                    last_error = RegistryProviderError(
                        "Companies House request timed out",
                        code="timeout",
                        status_code=504,
                        retryable=True,
                    )
                    logger.warning(
                        "Companies House timeout (attempt=%s, correlation_id=%s): %s",
                        attempt + 1,
                        req_id,
                        exc,
                    )
                except httpx.HTTPError as exc:
                    last_error = RegistryProviderError(
                        "Companies House connection error",
                        code="connection_error",
                        status_code=502,
                        retryable=True,
                    )
                    logger.warning(
                        "Companies House HTTP error (attempt=%s, correlation_id=%s): %s",
                        attempt + 1,
                        req_id,
                        exc,
                    )
                else:
                    if response.status_code == 200:
                        try:
                            data = response.json()
                        except ValueError as exc:
                            raise RegistryProviderError(
                                "Invalid JSON returned by Companies House",
                                code="invalid_response",
                                status_code=502,
                                retryable=False,
                            ) from exc
                        if not isinstance(data, dict):
                            raise RegistryProviderError(
                                "Unexpected response format from Companies House",
                                code="invalid_response",
                                status_code=502,
                                retryable=False,
                            )
                        return data

                    err = self._map_http_error(response.status_code)
                    if not err.retryable:
                        raise err
                    last_error = err

                if attempt < self._max_retries - 1:
                    await asyncio.sleep(0.5 * (2**attempt))

        assert last_error is not None
        raise last_error

    @staticmethod
    def _map_http_error(status_code: int) -> RegistryProviderError:
        if status_code == 400:
            return RegistryProviderError(
                "Invalid search request sent to Companies House",
                code="bad_request",
                status_code=400,
                retryable=False,
            )
        if status_code == 401:
            return RegistryProviderError(
                "Companies House authentication failed",
                code="unauthorized",
                status_code=401,
                retryable=False,
            )
        if status_code == 403:
            return RegistryProviderError(
                "Companies House access forbidden",
                code="forbidden",
                status_code=403,
                retryable=False,
            )
        if status_code == 404:
            return RegistryProviderError(
                "Company not found in Companies House",
                code="not_found",
                status_code=404,
                retryable=False,
            )
        if status_code == 429:
            return RegistryProviderError(
                "Companies House rate limit exceeded",
                code="rate_limited",
                status_code=429,
                retryable=True,
            )
        if status_code in _TRANSIENT_STATUS_CODES:
            return RegistryProviderError(
                f"Companies House transient error ({status_code})",
                code="provider_unavailable",
                status_code=502,
                retryable=True,
            )
        return RegistryProviderError(
            f"Companies House returned HTTP {status_code}",
            code="provider_error",
            status_code=502,
            retryable=False,
        )

    async def search_companies(
        self,
        query: str,
        *,
        items_per_page: int = 20,
        start_index: int = 0,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/search/companies",
            params={"q": query, "items_per_page": items_per_page, "start_index": start_index},
            correlation_id=correlation_id,
        )

    async def get_company_profile(
        self,
        company_number: str,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/company/{company_number.strip()}",
            correlation_id=correlation_id,
        )
