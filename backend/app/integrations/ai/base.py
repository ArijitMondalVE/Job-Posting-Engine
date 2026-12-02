"""Abstract base class for AI job generation providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.integrations.ai.schemas import AIJobGenerationInput, AIProviderResponse


class AIProvider(ABC):
    """Provider-independent interface for structured job generation."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Canonical provider identifier (e.g. 'mock', 'openai')."""

    @abstractmethod
    async def generate_job(
        self,
        prompt_payload: dict[str, Any],
        generation_input: AIJobGenerationInput,
    ) -> AIProviderResponse:
        """Generate a structured job posting from a sanitized prompt payload."""
