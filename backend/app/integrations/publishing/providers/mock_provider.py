"""Deterministic mock publishing provider for offline testing and demos."""

from __future__ import annotations

import uuid

from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.exceptions import (
    PublishingAuthError,
    PublishingRateLimitError,
    PublishingTransientError,
    PublishingUnknownOutcomeError,
    PublishingValidationError,
)
from app.integrations.publishing.schemas import (
    NormalizedPublishingResult,
    PublishingPayload,
)


class MockPublishingProvider(PublishingProvider):
    """Configurable deterministic mock provider that never contacts Indeed."""

    def __init__(
        self,
        *,
        scenario: str = "success",
        reconcile_outcome: str = "published",
    ) -> None:
        self._scenario = scenario
        self._reconcile_outcome = reconcile_outcome
        self._seen_keys: dict[str, NormalizedPublishingResult] = {}

    @property
    def provider_name(self) -> str:
        return "mock"

    async def publish_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        if self._scenario == "validation_rejected":
            raise PublishingValidationError("Mock provider rejected job payload.")
        if self._scenario == "auth_failure":
            raise PublishingAuthError("Mock provider rejected credentials.")
        if self._scenario == "rate_limited":
            raise PublishingRateLimitError("Mock provider rate limit exceeded.")
        if self._scenario == "transient_failure":
            raise PublishingTransientError("Mock provider temporary 503 failure.")
        if self._scenario == "unknown_outcome":
            raise PublishingUnknownOutcomeError(
                "Mock provider timed out after sending mutation; outcome unknown.",
                request_reference=f"mock-req-{payload.idempotency_key[:12]}",
            )
        if self._scenario == "duplicate_request" and payload.idempotency_key in self._seen_keys:
            return self._seen_keys[payload.idempotency_key]

        ref = f"mock-post-{uuid.uuid5(uuid.NAMESPACE_DNS, payload.sourced_posting_id).hex[:12]}"
        result = NormalizedPublishingResult(
            status="PUBLISHED",
            provider=self.provider_name,
            environment="mock",
            is_mock=True,
            provider_reference=ref,
            sourced_posting_id=payload.sourced_posting_id,
            details={"mode": "mock_deterministic", "title": payload.title},
        )
        self._seen_keys[payload.idempotency_key] = result
        return result

    async def update_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        if self._scenario == "update_failed":
            raise PublishingValidationError(
                "Mock provider update rejected.", code="update_failed"
            )
        if self._scenario == "unknown_outcome":
            raise PublishingUnknownOutcomeError(
                "Mock update timed out; outcome unknown.",
                request_reference=f"mock-upd-{payload.idempotency_key[:12]}",
            )
        return NormalizedPublishingResult(
            status="UPDATED",
            provider=self.provider_name,
            environment="mock",
            is_mock=True,
            provider_reference=f"mock-upd-{payload.sourced_posting_id[:12]}",
            sourced_posting_id=payload.sourced_posting_id,
            details={"mode": "mock_update", "version_id": payload.job_version_id},
        )

    async def expire_job(
        self,
        *,
        sourced_posting_id: str,
        indeed_employer_id: str,
        idempotency_key: str,
    ) -> NormalizedPublishingResult:
        return NormalizedPublishingResult(
            status="EXPIRED",
            provider=self.provider_name,
            environment="mock",
            is_mock=True,
            provider_reference=f"mock-exp-{sourced_posting_id[:12]}",
            sourced_posting_id=sourced_posting_id,
            details={"employer_id": indeed_employer_id, "idempotency_key": idempotency_key},
        )

    async def get_status(
        self, *, sourced_posting_id: str
    ) -> NormalizedPublishingResult:
        return NormalizedPublishingResult(
            status="PUBLISHED",
            provider=self.provider_name,
            environment="mock",
            is_mock=True,
            provider_reference=f"mock-status-{sourced_posting_id[:12]}",
            sourced_posting_id=sourced_posting_id,
        )

    async def reconcile_request(
        self,
        *,
        sourced_posting_id: str,
        idempotency_key: str,
        operation: str,
    ) -> NormalizedPublishingResult:
        if self._reconcile_outcome == "failed":
            return NormalizedPublishingResult(
                status="FAILED",
                provider=self.provider_name,
                environment="mock",
                is_mock=True,
                sourced_posting_id=sourced_posting_id,
                error_code="reconciled_not_found",
                error_message_safe="Reconciliation confirmed posting was not created.",
            )
        if self._reconcile_outcome == "unknown":
            return NormalizedPublishingResult(
                status="UNKNOWN",
                provider=self.provider_name,
                environment="mock",
                is_mock=True,
                sourced_posting_id=sourced_posting_id,
                error_code="still_unknown",
                error_message_safe="Provider state remains indeterminate.",
            )
        return NormalizedPublishingResult(
            status="PUBLISHED" if operation != "EXPIRE" else "EXPIRED",
            provider=self.provider_name,
            environment="mock",
            is_mock=True,
            provider_reference=f"mock-rec-{sourced_posting_id[:12]}",
            sourced_posting_id=sourced_posting_id,
            details={"reconciled": True, "idempotency_key": idempotency_key},
        )
