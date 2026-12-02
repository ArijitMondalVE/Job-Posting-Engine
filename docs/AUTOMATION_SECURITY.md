# Automation Security & Authorization Controls (Phase 10)

- **No Arbitrary Code Execution**: Only explicitly registered handler types in `HANDLER_REGISTRY` and restricted JSON conditions (`equals`, `not_equals`, `exists`, `in`) are permitted.
- **Authorization Revalidation**: `revalidate_company_authorization()` re-checks company lifecycle (`not SUSPENDED / OPTED_OUT`) and non-revoked `CompanyAuthorization` before every sensitive step (`DNS_EXECUTION`, `EMAIL_CONFIGURATION`, `JOB_GENERATION`, `JOB_MODIFICATION`, `JOB_PUBLISHING`).
- **RBAC**: 15 granular `automation.*` permissions enforced on all `/api/v1/automation/*` endpoints alongside `enforce_company_scope()`.
- **Concurrency & Secrets**: `AUTOMATION_MAX_CONCURRENT_WORKFLOWS` bounds per-company runs; secrets are never stored in workflow inputs, contexts, results, or Celery payloads.
