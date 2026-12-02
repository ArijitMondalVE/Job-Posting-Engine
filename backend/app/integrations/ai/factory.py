"""Factory for resolving the configured AI job generation provider."""

from __future__ import annotations

from app.core.config import get_settings
from app.integrations.ai.base import AIProvider
from app.integrations.ai.exceptions import AIConfigurationError
from app.integrations.ai.providers.mock_provider import MockAIProvider
from app.integrations.ai.providers.openai_provider import OpenAIProvider


def get_ai_provider(provider_override: str | None = None) -> AIProvider:
    """Instantiate the configured AIProvider (defaults to deterministic MockAIProvider)."""
    settings = get_settings()
    provider_name = (provider_override or settings.AI_PROVIDER or "mock").strip().lower()

    if provider_name == "mock":
        return MockAIProvider(model_name=settings.AI_MODEL or "mock-job-writer-v1")

    if provider_name == "openai":
        return OpenAIProvider(
            api_key=settings.AI_API_KEY,
            model_name=settings.AI_MODEL or "gpt-4o-mini",
            base_url=settings.AI_BASE_URL or "https://api.openai.com/v1",
            timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            max_retries=settings.AI_MAX_RETRIES,
            max_output_tokens=settings.AI_MAX_OUTPUT_TOKENS,
        )

    raise AIConfigurationError(f"Unsupported AI_PROVIDER: {provider_name}")
