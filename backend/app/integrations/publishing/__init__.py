"""Publishing provider abstraction package."""

from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.exceptions import (
    PublishingAuthError,
    PublishingGateClosedError,
    PublishingProviderError,
    PublishingRateLimitError,
    PublishingTransientError,
    PublishingUnknownOutcomeError,
    PublishingValidationError,
)
from app.integrations.publishing.factory import get_publishing_provider
from app.integrations.publishing.schemas import (
    NormalizedPublishingResult,
    PublishingPayload,
)

__all__ = [
    "NormalizedPublishingResult",
    "PublishingAuthError",
    "PublishingGateClosedError",
    "PublishingPayload",
    "PublishingProvider",
    "PublishingProviderError",
    "PublishingRateLimitError",
    "PublishingTransientError",
    "PublishingUnknownOutcomeError",
    "PublishingValidationError",
    "get_publishing_provider",
]
