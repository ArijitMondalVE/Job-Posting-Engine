"""Factory for resolving the configured job publishing provider."""

from __future__ import annotations

from app.core.config import get_settings
from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.exceptions import PublishingGateClosedError
from app.integrations.publishing.providers.indeed_provider import (
    IndeedPublishingProvider,
)
from app.integrations.publishing.providers.mock_provider import MockPublishingProvider


def get_publishing_provider(
    provider_override: str | None = None,
    *,
    partner_approved: bool = False,
    job_sync_provisioned: bool = False,
    required_scopes_present: bool = False,
) -> PublishingProvider:
    """Resolve the active PublishingProvider. Never silently falls back from indeed to mock."""
    settings = get_settings()
    name = (provider_override or settings.PUBLISHING_PROVIDER or "mock").strip().lower()

    if name == "mock":
        return MockPublishingProvider()

    if name == "indeed":
        return IndeedPublishingProvider(
            settings=settings,
            partner_approved=partner_approved,
            job_sync_provisioned=job_sync_provisioned,
            required_scopes_present=required_scopes_present,
        )

    raise PublishingGateClosedError(
        f"Unsupported publishing provider: {name}",
        code="unsupported_publishing_provider",
    )
