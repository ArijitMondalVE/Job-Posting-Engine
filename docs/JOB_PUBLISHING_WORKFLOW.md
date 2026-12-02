# Controlled Job Publishing Workflow (Phase 8)

## Lifecycle & State Machine
`backend/app/services/publishing/lifecycle_service.py` enforces valid transitions across `DRAFT`, `GENERATED`, `VALIDATED`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `CHANGES_REQUESTED`, `PUBLISH_REQUESTED`, `PUBLISHED`, `PUBLISH_FAILED`, `PUBLISH_STATUS_UNKNOWN`, `UPDATE_PENDING`, `EXPIRY_PENDING`, `EXPIRED`, and `ARCHIVED`.

## Provider Abstraction
- `PublishingProvider` (`backend/app/integrations/publishing/base.py`) defines `publish_job`, `update_job`, `expire_job`, `get_status`, and `reconcile_request`.
- `MockPublishingProvider` (`PUBLISHING_PROVIDER=mock`) simulates deterministic outcomes offline and marks results `is_mock=True`, `environment="mock"`.
- `IndeedPublishingProvider` (`PUBLISHING_PROVIDER=indeed`) reuses Phase 6 `IndeedJobSyncAdapter` behind strict production gates (`INDEED_PRODUCTION_PUBLISHING_ENABLED=false` by default).

## Explicit Confirmation & Eligibility
- Every publishing request requires `confirmed_by_user=True`.
- `evaluate_job_publishing_eligibility()` verifies Company (`ACTIVE_PAID_CLIENT`, active `INDEED_DATA_SHARING` consent, `ACTIVE_PAID` subscription), Indeed (`IndeedEmployerMapping`, `IndeedCareerSiteReadiness`, `IndeedPartnerConfig` gates), and Job (exact version approved, validation passed, quality >= `PUBLISHING_MIN_QUALITY_SCORE`, not archived, no duplicate active request).
- Celery tasks (`execute_publishing_task`, `reconcile_publishing_task`, `expire_job_task`) run on the `job_publishing` queue.


## Phase 9 Modification Publishing Rule
- Modified versions created from AI proposals cannot be published until explicitly approved via Phase 8 `JobApproval` and re-evaluated for publishing eligibility.
