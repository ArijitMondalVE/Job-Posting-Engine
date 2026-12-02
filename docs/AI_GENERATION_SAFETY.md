# AI Generation Safety & Provenance Controls (Phase 7)

## Prompt Injection Defense
- `sanitize_user_text()` in `backend/app/services/job_generation/prompt_builder.py` strips ASCII control characters and neutralizes common prompt-injection markers (`ignore previous instructions`, `system:`, `<|im_start|>`, `[INST]`).
- All untrusted user parameters are serialized inside `<user_input>` tags, separated from system instructions.
- Token budgets (`AI_MAX_INPUT_TOKENS`, `AI_MAX_OUTPUT_TOKENS`) are enforced before provider invocation.

## Anti-Hallucination & Provenance Validation
`validate_generated_job()` in `backend/app/services/job_generation/job_validator.py` enforces:
- `UNVERIFIED_SALARY`: Rejects any generated salary range when no salary was provided in the verified input.
- `UNVERIFIED_BENEFITS`: Rejects generated benefits when no benefits were provided in the verified input.
- `UNVERIFIED_REMOTE_ELIGIBILITY`: Rejects `REMOTE` workplace classification unless explicitly requested.
- `PLACEHOLDER_CONTENT`: Rejects `TBD`, `TODO`, `Lorem ipsum`, or `[insert ...]` placeholders.
- `BIASED_LANGUAGE`: Rejects discriminatory age, gender, or protected-class phrasing.
- `UNVERIFIED_CLAIM`: Flags unverified superlatives (`Fortune 500`, `award-winning`, `#1 workplace`).

## Security & Tenant Isolation
- AI API keys (`AI_API_KEY`) and raw system prompts are never returned to the frontend.
- All endpoints enforce RBAC (`jobs.create`, `jobs.generate`, `jobs.update`, `jobs.regenerate`, `jobs.validate`, `jobs.archive`, `jobs.quality.read`, `jobs.versions.read`) and `enforce_company_scope()` tenant isolation.
- All lifecycle actions emit `AuditLog` entries (`job.generated`, `job.edited_manually`, `job.regenerated`, `job.validated`, `job.archived`).


## Phase 9 Modification Safety Extension
- All modification proposals classify claims into `VERIFIED_COMPANY_DATA`, `SOURCE_JOB_DATA`, `USER_CONFIRMED`, `AI_INFERRED`, or `UNKNOWN` (`docs/AI_MODIFICATION_SAFETY.md`).
