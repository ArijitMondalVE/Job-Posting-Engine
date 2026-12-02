# Job Data Model & Versioning (Phase 7)

Migration: `backend/migrations/versions/0007_ai_job_generation.py`

## Tables

### `jobs`
Internal structured job record scoped to `companies.id`:
- `id` (UUID PK), `company_id` (FK `companies.id` CASCADE)
- `title`, `normalized_title`
- `structured_data` (JSON snapshot of the active version)
- `employment_type`, `work_arrangement`, `location`
- `status`: `DRAFT`, `GENERATION_PENDING`, `GENERATED`, `NEEDS_REVIEW`, `VALIDATED`, `REJECTED`, `ARCHIVED`
- `current_version_number` (int)
- `created_by`, `updated_by`, `created_at`, `updated_at`

### `job_generation_requests`
Tracks AI generation requests and idempotency:
- `id` (UUID PK), `company_id`, `job_id`, `requested_by`
- `provider`, `model`, `input_payload` (JSON)
- `request_status`: `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`
- `idempotency_key` (unique)
- `error_details`, `created_at`, `completed_at`

### `job_generation_versions`
Immutable version history (`uq_job_version_number` on `(job_id, version_number)`):
- `id` (UUID PK), `job_id`, `version_number`
- `structured_output`, `provenance_metadata`, `provider_metadata`
- `prompt_version`, `validation_result`, `quality_score`
- `created_by`, `created_at`
- Both AI regenerations (`POST /jobs/{id}/regenerate`) and manual edits (`PATCH /jobs/{id}`) append a new version without mutating prior versions.

### `job_quality_evaluations`
Explainable deterministic quality scoring linked to `job_generation_versions.id`:
- `overall_score` (0–100)
- `criterion_scores` (JSON)
- `warnings` (JSON list)
- `improvement_suggestions` (JSON list)
- `evaluated_at`


## Phase 9 Tables (`0009_ai_job_modification`)
- `job_modification_proposals`: Tracks AI modification/conversion proposals tied to `source_version_id` and optional `accepted_version_id`.
- `remote_eligibility_evaluations`: Persists deterministic remote/hybrid conversion evaluations.
- `job_modification_actions`: Append-only proposal lifecycle audit trail.
- `job_version_comparisons`: Persists deterministic side-by-side diffs and material-change classifications.
