import asyncio
import logging
import uuid
from typing import Any

import httpx

from app.integrations.indeed.auth import IndeedOAuthClient
from app.integrations.indeed.exceptions import IndeedAPIError
from app.integrations.indeed.schemas import GraphQLResponse

logger = logging.getLogger(__name__)


class IndeedGraphQLClient:
    """Async GraphQL client for the official Indeed API."""

    def __init__(
        self,
        *,
        oauth_client: IndeedOAuthClient,
        graphql_url: str = "https://apis.indeed.com/graphql",
        timeout_seconds: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._oauth = oauth_client
        self._graphql_url = graphql_url
        self._timeout = timeout_seconds
        self._transport = transport

    async def execute(
        self,
        *,
        query: str,
        variables: dict[str, Any] | None = None,
        is_mutation: bool = False,
        correlation_id: str | None = None,
    ) -> GraphQLResponse:
        """
        Execute a GraphQL query or mutation.

        - Validates HTTP status AND GraphQL `errors` array even on HTTP 200.
        - Retries transient HTTP/network failures ONLY for queries (never blindly for mutations).
        """
        req_id = correlation_id or str(uuid.uuid4())
        max_attempts = 1 if is_mutation else 3
        last_error: IndeedAPIError | None = None

        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(max_attempts):
                token = await self._oauth.get_access_token(correlation_id=req_id)
                try:
                    res = await client.post(
                        self._graphql_url,
                        json={"query": query, "variables": variables or {}},
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                            "X-Correlation-ID": req_id,
                        },
                    )
                except httpx.TimeoutException as exc:
                    last_error = IndeedAPIError(
                        "Indeed GraphQL request timed out",
                        code="graphql_timeout",
                        status_code=504,
                        retryable=not is_mutation,
                    )
                    logger.warning("Indeed GraphQL timeout (correlation_id=%s): %s", req_id, exc)
                except httpx.HTTPError as exc:
                    last_error = IndeedAPIError(
                        "Indeed GraphQL connection error",
                        code="graphql_connection_error",
                        status_code=502,
                        retryable=not is_mutation,
                    )
                    logger.warning("Indeed GraphQL HTTP error (correlation_id=%s): %s", req_id, exc)
                else:
                    if res.status_code == 401:
                        self._oauth.invalidate_token()
                        raise IndeedAPIError(
                            "Indeed GraphQL authentication rejected",
                            code="unauthorized",
                            status_code=401,
                            retryable=False,
                        )
                    if res.status_code == 429 or res.status_code >= 500:
                        last_error = IndeedAPIError(
                            f"Indeed GraphQL transient HTTP {res.status_code}",
                            code="rate_limited" if res.status_code == 429 else "provider_unavailable",
                            status_code=429 if res.status_code == 429 else 502,
                            retryable=not is_mutation,
                        )
                    elif res.status_code >= 400:
                        raise IndeedAPIError(
                            f"Indeed GraphQL HTTP {res.status_code}",
                            code="bad_request",
                            status_code=res.status_code,
                            retryable=False,
                        )
                    else:
                        try:
                            payload = res.json()
                        except ValueError as exc:
                            raise IndeedAPIError(
                                "Invalid JSON returned by Indeed GraphQL",
                                code="invalid_response",
                                status_code=502,
                                retryable=False,
                            ) from exc

                        gql_errors = payload.get("errors") or []
                        if gql_errors:
                            raise IndeedAPIError(
                                "Indeed GraphQL returned operation errors",
                                code="graphql_errors",
                                status_code=422,
                                retryable=False,
                                graphql_errors=gql_errors,
                            )
                        return GraphQLResponse(data=payload.get("data"), errors=[])

                if attempt < max_attempts - 1 and last_error and last_error.retryable:
                    await asyncio.sleep(0.2 * (2**attempt))
                else:
                    break

        assert last_error is not None
        raise last_error
