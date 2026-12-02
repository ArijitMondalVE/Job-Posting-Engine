"""Indeed publishing provider reusing Phase 6 OAuth/GraphQL adapter with strict live gates."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.integrations.indeed.adapters.job_sync_adapter import (
    BaseIndeedJobSyncAdapter,
    IndeedJobSyncAdapter,
)
from app.integrations.indeed.auth import IndeedOAuthClient
from app.integrations.indeed.client import IndeedGraphQLClient
from app.integrations.indeed.exceptions import IndeedAPIError
from app.integrations.indeed.schemas import SourcedJobPostingContract
from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.exceptions import (
    PublishingGateClosedError,
    PublishingProviderError,
    PublishingUnknownOutcomeError,
)
from app.integrations.publishing.schemas import (
    NormalizedPublishingResult,
    PublishingPayload,
)


class IndeedPublishingProvider(PublishingProvider):
    """Controlled Indeed Job Sync provider with strict production mutation gates."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        adapter: BaseIndeedJobSyncAdapter | None = None,
        partner_approved: bool = False,
        job_sync_provisioned: bool = False,
        required_scopes_present: bool = False,
    ) -> None:
        self._settings = settings or get_settings()
        self._adapter = adapter
        self._partner_approved = partner_approved
        self._job_sync_provisioned = job_sync_provisioned
        self._required_scopes_present = required_scopes_present

    @property
    def provider_name(self) -> str:
        return "indeed"

    def _enforce_live_gates(self) -> None:
        if not self._settings.INDEED_PRODUCTION_PUBLISHING_ENABLED:
            raise PublishingGateClosedError(
                "INDEED_PRODUCTION_PUBLISHING_ENABLED is false.",
                code="production_publishing_disabled",
            )
        if not self._partner_approved:
            raise PublishingGateClosedError(
                "Indeed partner approval is not established.",
                code="production_publishing_disabled",
            )
        if not (self._settings.INDEED_CLIENT_ID and self._settings.INDEED_CLIENT_SECRET):
            raise PublishingGateClosedError(
                "Indeed production credentials are not configured.",
                code="production_publishing_disabled",
            )
        if not self._job_sync_provisioned or not self._required_scopes_present:
            raise PublishingGateClosedError(
                "Indeed Job Sync provisioning or required scopes are absent.",
                code="production_publishing_disabled",
            )

    def _get_adapter(self) -> BaseIndeedJobSyncAdapter:
        if self._adapter is not None:
            return self._adapter
        oauth = IndeedOAuthClient(
            client_id=self._settings.INDEED_CLIENT_ID,
            client_secret=self._settings.INDEED_CLIENT_SECRET,
            token_url=self._settings.INDEED_OAUTH_TOKEN_URL,
        )
        gql = IndeedGraphQLClient(
            oauth_client=oauth,
            graphql_url=self._settings.INDEED_GRAPHQL_URL,
        )
        return IndeedJobSyncAdapter(
            graphql_client=gql,
            environment=self._settings.INDEED_ENVIRONMENT,
            production_publishing_enabled=self._settings.INDEED_PRODUCTION_PUBLISHING_ENABLED,
        )

    async def publish_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        self._enforce_live_gates()
        contract = SourcedJobPostingContract(
            sourced_posting_id=payload.sourced_posting_id,
            employer_id=payload.indeed_employer_id,
            title=payload.title,
            description=payload.description,
            location=payload.location,
            employment_type=payload.employment_type,
        )
        try:
            res = await self._get_adapter().create_sourced_job_postings([contract])
        except IndeedAPIError as exc:
            if exc.code == "production_publishing_disabled":
                raise PublishingGateClosedError(str(exc), code=exc.code) from exc
            if exc.code == "graphql_timeout":
                raise PublishingUnknownOutcomeError(
                    "Indeed GraphQL mutation timed out; outcome unknown."
                ) from exc
            raise PublishingProviderError(
                str(exc), code=exc.code, retryable=exc.retryable
            ) from exc

        return NormalizedPublishingResult(
            status="PUBLISHED",
            provider=self.provider_name,
            environment=self._settings.INDEED_ENVIRONMENT,
            is_mock=False,
            provider_reference=str(res.details.get("id") or payload.sourced_posting_id),
            sourced_posting_id=payload.sourced_posting_id,
            details=res.details,
        )

    async def update_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        res = await self.publish_job(payload)
        res.status = "UPDATED"
        return res

    async def expire_job(
        self,
        *,
        sourced_posting_id: str,
        indeed_employer_id: str,
        idempotency_key: str,
    ) -> NormalizedPublishingResult:
        self._enforce_live_gates()
        try:
            res = await self._get_adapter().expire_sourced_jobs([sourced_posting_id])
        except IndeedAPIError as exc:
            if exc.code == "production_publishing_disabled":
                raise PublishingGateClosedError(str(exc), code=exc.code) from exc
            if exc.code == "graphql_timeout":
                raise PublishingUnknownOutcomeError(
                    "Indeed expire mutation timed out; outcome unknown."
                ) from exc
            raise PublishingProviderError(
                str(exc), code=exc.code, retryable=exc.retryable
            ) from exc

        return NormalizedPublishingResult(
            status="EXPIRED",
            provider=self.provider_name,
            environment=self._settings.INDEED_ENVIRONMENT,
            is_mock=False,
            provider_reference=sourced_posting_id,
            sourced_posting_id=sourced_posting_id,
            details=res.details,
        )

    async def get_status(
        self, *, sourced_posting_id: str
    ) -> NormalizedPublishingResult:
        if not (self._settings.INDEED_CLIENT_ID and self._settings.INDEED_CLIENT_SECRET):
            raise PublishingGateClosedError(
                "Indeed credentials are not configured.",
                code="production_publishing_disabled",
            )
        res = await self._get_adapter().find_employer_jobs(first=10)
        return NormalizedPublishingResult(
            status="UNKNOWN",
            provider=self.provider_name,
            environment=self._settings.INDEED_ENVIRONMENT,
            is_mock=False,
            sourced_posting_id=sourced_posting_id,
            details=res.details,
        )

    async def reconcile_request(
        self,
        *,
        sourced_posting_id: str,
        idempotency_key: str,
        operation: str,
    ) -> NormalizedPublishingResult:
        return await self.get_status(sourced_posting_id=sourced_posting_id)
