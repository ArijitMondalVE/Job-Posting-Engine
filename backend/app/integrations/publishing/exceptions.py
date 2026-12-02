"""Custom exceptions for the publishing provider abstraction."""


class PublishingProviderError(Exception):
    """Base exception for publishing provider errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "publishing_provider_error",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class PublishingValidationError(PublishingProviderError):
    """Provider rejected the payload due to validation rules."""

    def __init__(self, message: str, *, code: str = "validation_rejected") -> None:
        super().__init__(message, code=code, retryable=False)


class PublishingAuthError(PublishingProviderError):
    """Provider authentication or authorization failed."""

    def __init__(self, message: str, *, code: str = "auth_failure") -> None:
        super().__init__(message, code=code, retryable=False)


class PublishingRateLimitError(PublishingProviderError):
    """Provider rate-limited the publishing operation."""

    def __init__(self, message: str, *, code: str = "rate_limited") -> None:
        super().__init__(message, code=code, retryable=True)


class PublishingTransientError(PublishingProviderError):
    """Temporary upstream provider error safe to retry after verification."""

    def __init__(self, message: str, *, code: str = "transient_failure") -> None:
        super().__init__(message, code=code, retryable=True)


class PublishingUnknownOutcomeError(PublishingProviderError):
    """Ambiguous outcome (e.g., timeout after sending mutation) requiring reconciliation."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "unknown_outcome",
        request_reference: str | None = None,
    ) -> None:
        super().__init__(message, code=code, retryable=False)
        self.request_reference = request_reference


class PublishingGateClosedError(PublishingProviderError):
    """Raised when live Indeed publishing gates are not satisfied."""

    def __init__(
        self,
        message: str = "Production publishing is disabled.",
        *,
        code: str = "production_publishing_disabled",
    ) -> None:
        super().__init__(message, code=code, retryable=False)
