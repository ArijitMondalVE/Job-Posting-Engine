"""Custom exceptions for the AI provider abstraction layer."""


class AIProviderError(Exception):
    """Base exception for AI provider failures."""


class AIConfigurationError(AIProviderError):
    """Raised when AI provider configuration is invalid or missing."""


class AIProviderTimeoutError(AIProviderError):
    """Raised when an AI provider call times out."""


class AIProviderRateLimitError(AIProviderError):
    """Raised when an AI provider rate-limits requests."""


class AIResponseValidationError(AIProviderError):
    """Raised when an AI provider response cannot be parsed or fails schema validation."""


class AIPromptBudgetExceededError(AIProviderError):
    """Raised when the constructed prompt exceeds the configured token budget."""
