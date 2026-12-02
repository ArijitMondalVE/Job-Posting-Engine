# Job Version Comparison & Material Change Detection (Phase 9)

Implemented in `backend/app/services/job_modification/version_comparison_service.py`.

## Deterministic Diffing
`compute_structured_comparison()` compares exact `JobGenerationVersion` snapshots across:
- Title & work arrangement (`ONSITE`, `HYBRID`, `REMOTE`, `UNKNOWN`)
- Summary description
- Responsibilities added / removed
- Required qualifications added / removed
- Skills added / removed
- Compensation & employment conditions

## Material Change Classification
Changes are deterministically classified into:
- `STYLISTIC` (non-material readability/formatting updates)
- `CONTENT`, `COMPENSATION`, `EMPLOYMENT_CONDITION`, `LOCATION`, `WORK_ARRANGEMENT`, `QUALIFICATION` (material changes)

Persisted in `job_version_comparisons` via `GET /api/v1/jobs/{job_id}/compare`.
