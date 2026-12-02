import asyncio
import logging
import time
import uuid

import httpx

from app.integrations.indeed.exceptions import IndeedAPIError

logger = logging.getLogger(__name__)


class IndeedOAuthClient:
    """
    Two-legged OAuth 2.0 client_credentials authentication for Indeed Job Sync API.

    Note: Job Sync uses two-legged client credentials (not three-legged employer OAuth).
    """

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        token_url: str = "https://apis.indeed.com/oauth/v2/tokens",
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._token_url = token_url
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._transport = transport

        self._cached_token: str | None = None
        self._expires_at_monotonic: float = 0.0
        self._lock = asyncio.Lock()

    def invalidate_token(self) -> None:
        """Clear cached OAuth token."""
        self._cached_token = None
        self._expires_at_monotonic = 0.0

    def _is_token_valid(self) -> bool:
        return bool(self._cached_token) and time.monotonic() < (self._expires_at_monotonic - 60.0)

    async def get_access_token(self, *, correlation_id: str | None = None) -> str:
        """Return a valid cached access token or refresh it safely under concurrency."""
        if self._is_token_valid():
            assert self._cached_token is not None
            return self._cached_token

        async with self._lock:
            if self._is_token_valid():
                assert self._cached_token is not None
                return self._cached_token
            return await self._fetch_new_token(correlation_id=correlation_id)

    async def _fetch_new_token(self, *, correlation_id: str | None = None) -> str:
        if not self._client_id or not self._client_secret:
            raise IndeedAPIError(
                "Indeed OAuth client credentials are not configured",
                code="missing_credentials",
                status_code=503,
                retryable=False,
            )

        req_id = correlation_id or str(uuid.uuid4())
        last_error: IndeedAPIError | None = None

        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    res = await client.post(
                        self._token_url,
                        data={
                            "grant_type": "client_credentials",
                            "client_id": self._client_id,
                            "client_secret": self._client_secret,
                            "scope": "employer_access",
                        },
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "Accept": "application/json",
                            "X-Correlation-ID": req_id,
                        },
                    )
                except httpx.TimeoutException as exc:
                    last_error = IndeedAPIError(
                        "Indeed OAuth token endpoint timed out",
                        code="oauth_timeout",
                        status_code=504,
                        retryable=True,
                    )
                    logger.warning("Indeed OAuth timeout (correlation_id=%s): %s", req_id, exc)
                except httpx.HTTPError as exc:
                    last_error = IndeedAPIError(
                        "Indeed OAuth connection error",
                        code="oauth_connection_error",
                        status_code=502,
                        retryable=True,
                    )
                    logger.warning("Indeed OAuth HTTP error (correlation_id=%s): %s", req_id, exc)
                else:
                    if res.status_code == 200:
                        body = res.json()
                        token = body.get("access_token")
                        expires_in = int(body.get("expires_in", 3600))
                        if not token:
                            raise IndeedAPIError(
                                "Indeed OAuth response missing access_token",
                                code="invalid_oauth_response",
                                status_code=502,
                                retryable=False,
                            )
                        self._cached_token = str(token)
                        self._expires_at_monotonic = time.monotonic() + max(expires_in, 120)
                        return self._cached_token

                    if res.status_code in {400, 401, 403}:
                        raise IndeedAPIError(
                            "Indeed OAuth authentication failed",
                            code="oauth_unauthorized",
                            status_code=401,
                            retryable=False,
                        )
                    if res.status_code == 429 or res.status_code >= 500:
                        last_error = IndeedAPIError(
                            f"Indeed OAuth transient error ({res.status_code})",
                            code="oauth_transient_error",
                            status_code=502,
                            retryable=True,
                        )
                    else:
                        raise IndeedAPIError(
                            f"Indeed OAuth error ({res.status_code})",
                            code="oauth_error",
                            status_code=502,
                            retryable=False,
                        )

                if attempt < self._max_retries:
                    await asyncio.sleep(0.2 * (2**attempt))

        assert last_error is not None
        raise last_error
