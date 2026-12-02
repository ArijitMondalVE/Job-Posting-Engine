"""AI provider abstraction package."""

from app.integrations.ai.base import AIProvider
from app.integrations.ai.exceptions import (
    AIConfigurationError,
    AIPromptBudgetExceededError,
    AIProviderError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AIResponseValidationError,
)
from app.integrations.ai.factory import get_ai_provider
from app.integrations.ai.schemas import (
    AICompanyContext,
    AIGeneratedJobOutput,
    AIJobGenerationInput,
    AIProviderResponse,
)

__all__ = [
    "AICompanyContext",
    "AIConfigurationError",
    "AIGeneratedJobOutput",
    "AIJobGenerationInput",
    "AIPromptBudgetExceededError",
    "AIProvider",
    "AIProviderError",
    "AIProviderRateLimitError",
    "AIProviderResponse",
    "AIProviderTimeoutError",
    "AIResponseValidationError",
    "get_ai_provider",
]
