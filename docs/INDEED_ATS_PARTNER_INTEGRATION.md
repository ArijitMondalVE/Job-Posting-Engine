# Indeed ATS Partner Integration Foundation

## 1. Official Indeed API Architecture

- **Job Sync API (GraphQL)**: `https://apis.indeed.com/graphql` using two-legged OAuth 2.0 `client_credentials` (`https://apis.indeed.com/oauth/v2/tokens`, scope `employer_access`).
- **Distinct Indeed APIs**:
  - **Job Sync API**: Primary ATS GraphQL API (`createSourcedJobPostings`, `expireSourcedJobsBySourcedPostingId`, `findEmployerJobsPartner`, `node`, `nodes`).
  - **Job Update API**: Not a substitute for Job Sync ATS integration.
  - **Employer Data API / Indeed Apply / Candidate Sync**: Tracked separately (`indeed_apply_status`); not provisioned in Phase 6.

## 2. Phase 6 Production Mutation Gate

- `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and `IndeedPartnerConfig.production_publishing_enabled=False`.
- `create_sourced_job_postings()` and `expire_sourced_jobs()` enforce `_enforce_mutation_gate()` and raise `403 production_publishing_disabled` in Phase 6. Production job publishing belongs to Phase 8.

## 3. Eligibility, Employer Mapping, Career-Site Readiness & Opt-Out

- **Employer Mapping (`IndeedEmployerMapping`)**: Enforces unique `indeed_employer_id` across companies and preserves history.
- **Commercial Eligibility (`IndeedCommercialSubscription`)**: Explicit auditable status (`ACTIVE_PAID` required); `ONBOARDED` alone does not imply paid status.
- **Career-Site Readiness (`IndeedCareerSiteReadiness`)**: Requires verified company domain ownership, public accessibility, and source-of-truth designation.
- **Eligibility Engine (`IndeedEligibilityEvaluation`)**: Evaluates 15 checks and records structured `ELIGIBLE`, `INELIGIBLE`, or `REQUIRES_REVIEW` results.
- **Opt-Out (`IndeedClientIntegration`)**: Immediately cancels pending sync events, marks tracked jobs `REQUIRES_RECONCILIATION`, and prevents silent reactivation.

## 4. Celery Queue & Sandbox Configuration

- Dedicated queue `indeed_sync` (`reconcile_indeed_sync_task`, `partner_health_check_task`).
- Set `INDEED_CLIENT_ID`, `INDEED_CLIENT_SECRET`, and `INDEED_ENVIRONMENT=sandbox` in `.env` when official sandbox credentials are available.


## Phase 8 Controlled Publishing Integration
- `IndeedPublishingProvider` (`backend/app/integrations/publishing/providers/indeed_provider.py`) wraps the Phase 6 `IndeedJobSyncAdapter` and enforces `INDEED_PRODUCTION_PUBLISHING_ENABLED`, partner approval, provisioning, scopes, eligibility, and exact-version approval before any live mutation.
- `indeed_mapper.py` (`MAPPING_VERSION = "2026-12.v1"`) maps approved `JobGenerationVersion` records to `SourcedJobPostingContract` using stable `sourced_posting_id` identifiers (`ajpe-job-{job.id}`).
