# Automation Recovery & Retry Management (Phase 10)

## Retry Strategies
Configured per step via `retry_policy` (`NO_RETRY`, `FIXED_DELAY`, `EXPONENTIAL_BACKOFF`):
- **Retryable**: `network_timeout`, `rate_limited`, `temporary_unavailable`, `redis_unavailable`, `db_transient_error`, `transient_failure`.
- **Permanent**: `authorization_revoked`, `company_suspended`, `company_opted_out`, `permission_denied`, `invalid_job_data`, `eligibility_failed`, `production_publishing_disabled`.
- **Ambiguous**: `unknown_outcome`, `graphql_timeout`, `dns_timeout_unknown` -> transitions step to `UNKNOWN` and execution to `NEEDS_RECONCILIATION` without blind retry.

## Recovery Manager
`recover_interrupted_workflows()` (`orchestration_recovery` Celery queue) detects expired worker leases, overdue `WorkflowApproval` checkpoints, due `RETRY_WAIT` steps, pending outbox events, and delegates unknown publishing states to Phase 8 `reconcile_unknown_publishing_requests()`.
