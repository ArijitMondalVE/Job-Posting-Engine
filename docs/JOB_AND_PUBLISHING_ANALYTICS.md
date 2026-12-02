# Job, Publishing & Modification Analytics

## Endpoints

- `GET /api/v1/analytics/jobs`: Aggregates job counts by status (`DRAFT`, `READY`, `PUBLISHED`, `ARCHIVED`, etc.), remote/hybrid eligibility counts, and modification request breakdowns.
- `GET /api/v1/analytics/publishing`: Aggregates `publishing_requests` by status (`PUBLISHED`, `FAILED`, `PENDING`, `PUBLISH_STATUS_UNKNOWN`, etc.), `publishing_attempts` counts, `publishing_sync_events` counts, and calculates Publishing Success Rate using only resolved `PUBLISHED` and `FAILED` outcomes.
- `GET /api/v1/analytics/modifications`: Summarizes `job_modification_requests` by status and remote/hybrid change requests.

## Data Honesty

- `PUBLISH_STATUS_UNKNOWN` is surfaced explicitly as its own bucket so operators can investigate uncertain Indeed sync states without inflating published totals.
