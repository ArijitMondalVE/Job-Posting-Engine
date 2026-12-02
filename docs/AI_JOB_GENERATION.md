# AI Job Generation Architecture (Phase 7)

## Overview
Phase 7 introduces the provider-independent AI Job Generation Engine (`backend/app/integrations/ai/` and `backend/app/services/job_generation/`). It generates structured, grounded, provenance-checked job drafts for verified client companies while keeping Indeed publishing disabled.

## Provider Abstraction
- `AIProvider` (`backend/app/integrations/ai/base.py`): Abstract base class defining `generate_job(prompt_payload, generation_input) -> AIProviderResponse`.
- `MockAIProvider` (`backend/app/integrations/ai/providers/mock_provider.py`): Deterministic offline provider (`AI_PROVIDER=mock`) for local development and automated testing.
- `OpenAIProvider` (`backend/app/integrations/ai/providers/openai_provider.py`): JSON-mode Chat Completions provider (`AI_PROVIDER=openai`) with timeouts, bounded retries, and strict Pydantic schema validation.
- `get_ai_provider()` (`backend/app/integrations/ai/factory.py`): Resolves the active provider from `AI_PROVIDER` and `AI_MODEL`.

## Generation Pipeline
1. **Company Context Retrieval** (`company_context_service.py`): Loads verified `Company` and `Domain` attributes.
2. **Prompt Construction** (`prompt_builder.py`): Sanitizes untrusted user fields, wraps them in `<user_input>` delimiters, and enforces `AI_MAX_INPUT_TOKENS`.
3. **AI Invocation**: Calls `AIProvider.generate_job(...)` and validates `AIGeneratedJobOutput`.
4. **Skills Normalization** (`skills_extraction_service.py`): Deduplicates and normalizes skills using canonical aliases.
5. **Deterministic Validation** (`job_validator.py`): Verifies structural completeness, compliance, and anti-hallucination provenance.
6. **Quality Scoring** (`job_quality_service.py`): Computes an explainable 0–100 score across 7 weighted criteria.
7. **Persistence & Audit**: Stores `Job`, `JobGenerationRequest`, immutable `JobGenerationVersion`, `JobQualityEvaluation`, and `AuditLog` entries.
8. **Async Worker** (`app/workers/job_generation_tasks.py`): Executes `generate_job_task` on the `job_generation` Celery queue.
