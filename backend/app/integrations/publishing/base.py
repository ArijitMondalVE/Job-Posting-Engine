"""Abstract base class for job publishing providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.integrations.publishing.schemas import (
    NormalizedPublishingResult,
    PublishingPayload,
)


class PublishingProvider(ABC):
    """Provider-independent interface for job submission, updates, expiration, and reconciliation."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Canonical provider identifier (e.g. 'mock', 'indeed')."""

    @abstractmethod
    async def publish_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        """Submit an approved job posting."""

    @abstractmethod
    async def update_job(self, payload: PublishingPayload) -> NormalizedPublishingResult:
        """Update an existing published job posting."""

    @abstractmethod
    async def expire_job(
        self,
        *,
        sourced_posting_id: str,
        indeed_employer_id: str,
        idempotency_key: str,
    ) -> NormalizedPublishingResult:
        """Expire an active published job posting."""

    @abstractmethod
    async def get_status(
        self, *, sourced_posting_id: str
    ) -> NormalizedPublishingResult:
        """Query current provider status for a sourced posting."""

    @abstractmethod
    async def reconcile_request(
        self,
        *,
        sourced_posting_id: str,
        idempotency_key: str,
        operation: str,
    ) -> NormalizedPublishingResult:
        """Reconcile an uncertain/unknown publishing request."""
