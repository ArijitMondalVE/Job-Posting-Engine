# AI Modification Safety & Provenance Controls (Phase 9)

## Prompt Security
- `build_modification_prompt()` separates `<company_context>`, `<source_job>`, and `<user_input>` sections and sanitizes user instructions via `sanitize_user_text()`.

## Claim Provenance Classification
`provenance_service.py` classifies claims into:
- `VERIFIED_COMPANY_DATA`
- `SOURCE_JOB_DATA`
- `USER_CONFIRMED`
- `AI_INFERRED`
- `UNKNOWN`

## Mandatory Guardrails
- `ensure_modification_authorized()` blocks modifications for `SUSPENDED`/`OPTED_OUT` companies or revoked `CompanyAuthorization` records.
- `validate_modification_proposal()` rejects proposals that silently remove physical attendance requirements (`PHYSICAL_REQUIREMENT_REMOVED`) or introduce unverified salary, benefits, or remote eligibility (`UNSUPPORTED_CLAIM:*`).
- Failed AI calls record `status="FAILED"` on the proposal without corrupting any existing `Job` or `JobGenerationVersion`.
