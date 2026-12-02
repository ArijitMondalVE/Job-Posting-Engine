import asyncio

import httpx
import pytest

from app.integrations.indeed.adapters.job_sync_adapter import (
    IndeedJobSyncAdapter,
    MockIndeedJobSyncAdapter,
)
from app.integrations.indeed.auth import IndeedOAuthClient
from app.integrations.indeed.client import IndeedGraphQLClient
from app.integrations.indeed.exceptions import IndeedAPIError
from app.integrations.indeed.schemas import SourcedJobPostingContract


async def test_oauth_token_acquisition_caching_and_invalidation() -> None:
    calls = 0

    def _handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"access_token": f"tok-{calls}", "expires_in": 3600})

    oauth = IndeedOAuthClient(
        client_id="cid", client_secret="csec", transport=httpx.MockTransport(_handler)
    )
    t1 = await oauth.get_access_token()
    t2 = await oauth.get_access_token()
    assert t1 == "tok-1"
    assert t2 == "tok-1"
    assert calls == 1

    oauth.invalidate_token()
    t3 = await oauth.get_access_token()
    assert t3 == "tok-2"
    assert calls == 2


async def test_oauth_concurrent_refresh_single_flight() -> None:
    calls = 0

    def _handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"access_token": "shared-tok", "expires_in": 3600})

    oauth = IndeedOAuthClient(
        client_id="cid", client_secret="csec", transport=httpx.MockTransport(_handler)
    )
    results = await asyncio.gather(*[oauth.get_access_token() for _ in range(5)])
    assert all(r == "shared-tok" for r in results)
    assert calls == 1


async def test_oauth_invalid_credentials_and_timeout() -> None:
    oauth_401 = IndeedOAuthClient(
        client_id="bad",
        client_secret="bad",
        transport=httpx.MockTransport(lambda _r: httpx.Response(401, json={"error": "invalid"})),
    )
    with pytest.raises(IndeedAPIError) as exc_401:
        await oauth_401.get_access_token()
    assert exc_401.value.code == "oauth_unauthorized"
    assert exc_401.value.retryable is False

    def _timeout(_r: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    oauth_to = IndeedOAuthClient(
        client_id="cid",
        client_secret="csec",
        max_retries=0,
        transport=httpx.MockTransport(_timeout),
    )
    with pytest.raises(IndeedAPIError) as exc_to:
        await oauth_to.get_access_token()
    assert exc_to.value.code == "oauth_timeout"
    assert exc_to.value.retryable is True


async def test_graphql_errors_despite_http_200_and_mutation_gate() -> None:
    oauth = IndeedOAuthClient(
        client_id="cid",
        client_secret="csec",
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        ),
    )

    def _gql_err(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": None, "errors": [{"message": "Invalid query"}]})

    gql = IndeedGraphQLClient(oauth_client=oauth, transport=httpx.MockTransport(_gql_err))
    with pytest.raises(IndeedAPIError) as exc:
        await gql.execute(query="query { test }")
    assert exc.value.code == "graphql_errors"
    assert len(exc.value.graphql_errors) == 1

    # Production mutations are disabled in Phase 6
    adapter = IndeedJobSyncAdapter(
        graphql_client=gql, environment="sandbox", production_publishing_enabled=False
    )
    posting = SourcedJobPostingContract(
        sourced_posting_id="job-1",
        employer_id="emp-1",
        title="Software Engineer",
        career_site_url="https://example.co.uk/jobs/1",
        description="Test role",
    )
    with pytest.raises(IndeedAPIError) as gate_exc:
        await adapter.create_sourced_job_postings([posting])
    assert gate_exc.value.code == "production_publishing_disabled"

    mock_adapter = MockIndeedJobSyncAdapter()
    with pytest.raises(IndeedAPIError) as mock_gate:
        await mock_adapter.expire_sourced_jobs(["job-1"])
    assert mock_gate.value.code == "production_publishing_disabled"
