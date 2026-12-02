"""OpenAI-compatible AI provider for live structured job generation."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from app.integrations.ai.base import AIProvider
from app.integrations.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIProviderRateLimitError,
    AIProviderTimeoutError,
    AIResponseValidationError,
)
from app.integrations.ai.schemas import (
    AIGeneratedJobOutput,
    AIJobGenerationInput,
    AIProviderResponse,
)


class OpenAIProvider(AIProvider):
    """OpenAI Chat Completions JSON-mode provider with bounded retries."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 30,
        max_retries: int = 2,
        max_output_tokens: int = 2000,
    ) -> None:
        if not api_key:
            raise AIConfigurationError("AI_API_KEY is required for OpenAIProvider.")
        self._api_key = api_key
        self._model_name = model_name
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._max_output_tokens = max_output_tokens

    @property
    def provider_name(self) -> str:
        return "openai"

    async def generate_job(
        self,
        prompt_payload: dict[str, Any],
        generation_input: AIJobGenerationInput,
    ) -> AIProviderResponse:
        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self._model_name,
            "temperature": 0.2,
            "max_tokens": self._max_output_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": prompt_payload["system_prompt"]},
                {"role": "user", "content": prompt_payload["user_prompt"]},
            ],
        }

        start = time.perf_counter()
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    response = await client.post(url, headers=headers, json=body)

                if response.status_code == 429:
                    last_error = AIProviderRateLimitError("OpenAI API rate limit exceeded.")
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    raise last_error

                if response.status_code >= 500:
                    last_error = AIProviderError(
                        f"OpenAI API upstream error: HTTP {response.status_code}"
                    )
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    raise last_error

                if response.status_code >= 400:
                    raise AIProviderError(
                        f"OpenAI API rejected request with HTTP {response.status_code}"
                    )

                payload = response.json()
                choices = payload.get("choices") or []
                if not choices:
                    raise AIResponseValidationError("OpenAI response contained no choices.")

                content = choices[0].get("message", {}).get("content", "")
                if not content:
                    raise AIResponseValidationError("OpenAI response message content was empty.")

                try:
                    parsed_json = json.loads(content)
                except json.JSONDecodeError as exc:
                    raise AIResponseValidationError("OpenAI response was not valid JSON.") from exc

                try:
                    output = AIGeneratedJobOutput.model_validate(parsed_json)
                except Exception as exc:
                    raise AIResponseValidationError(
                        f"OpenAI JSON failed AIGeneratedJobOutput validation: {exc}"
                    ) from exc

                usage = payload.get("usage") or {}
                elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
                return AIProviderResponse(
                    output=output,
                    provider_name=self.provider_name,
                    model_name=payload.get("model", self._model_name),
                    input_tokens=int(usage.get("prompt_tokens", 0)),
                    output_tokens=int(usage.get("completion_tokens", 0)),
                    total_tokens=int(usage.get("total_tokens", 0)),
                    latency_ms=elapsed_ms,
                    raw_metadata={"id": payload.get("id")},
                )
            except httpx.TimeoutException as exc:
                last_error = AIProviderTimeoutError("OpenAI API request timed out.")
                if attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from exc
            except AIProviderError:
                raise
            except httpx.HTTPError as exc:
                last_error = AIProviderError(f"OpenAI HTTP error: {exc}")
                if attempt < self._max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from exc

        raise last_error or AIProviderError("OpenAI provider failed unexpectedly.")
