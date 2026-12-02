# Publishing Idempotency & Reconciliation (Phase 8)

## Idempotency & Duplicate Protection
- `JobPublishingRequest.idempotency_key` has a database unique constraint (`uq_job_pub_req_idempotency`).
- Replaying a request with the same `idempotency_key` returns the existing `JobPublishingRequest` without issuing a duplicate external mutation.
- `indeed_mapper.py` generates stable `sourced_posting_id` (`ajpe-job-{job.id}`) across retries and updates.
- Database transactions are committed before invoking external network calls.

## Ambiguous Outcomes & Reconciliation
When a provider call times out or returns an indeterminate state (`PublishingUnknownOutcomeError`):
1. The request is marked `PUBLISH_STATUS_UNKNOWN` (never blindly retried).
2. `reconcile_publishing_request()` (`POST /api/v1/publishing/requests/{id}/reconcile` or Celery `reconcile_publishing_task`) queries the provider state safely.
3. Confirmed successes transition to `PUBLISHED` and update `IndeedJobMapping`; confirmed failures transition to `PUBLISH_FAILED`; unresolved states remain `PUBLISH_STATUS_UNKNOWN` for operator review.
