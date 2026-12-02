# Indeed Publishing Safety & Live Gates (Phase 8)

## Production Mutation Gates
`IndeedPublishingProvider` rejects live mutations with `production_publishing_disabled` unless ALL of the following are satisfied:
1. `INDEED_PRODUCTION_PUBLISHING_ENABLED=true`
2. Indeed Partner status is `APPROVED`
3. `INDEED_CLIENT_ID` and `INDEED_CLIENT_SECRET` are provisioned
4. Job Sync service status is `PROVISIONED` and developer agreement/scopes are accepted
5. Company & Job publishing eligibility evaluates without failures
6. Exact `JobGenerationVersion` is approved (`JobApproval.approval_status == "APPROVED"`)

## Safety Guarantees
- Never falls back silently from `indeed` to `mock`.
- Never represents mock results as live Indeed postings.
- Never stores plaintext Indeed OAuth tokens in `JobPublishingRequest`, `JobPublishingAttempt`, or Celery task arguments.
- Enforces tenant isolation (`enforce_company_scope()`) and RBAC permissions on all approval and publishing endpoints.
