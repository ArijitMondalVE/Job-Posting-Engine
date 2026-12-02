# API Specification (Phase 1)

Base URL: `/api/v1`

OpenAPI documentation is served at `/api/docs` (Swagger UI) and `/api/openapi.json`.

## Health Endpoints

### `GET /api/v1/health`
Returns application metadata and liveness status.

- **200 OK**:
```json
{
  "status": "ok",
  "service": "automated-job-engine-api",
  "version": "0.1.0",
  "environment": "development"
}
```

### `GET /api/v1/health/database`
Executes `SELECT 1` against PostgreSQL using the async SQLAlchemy engine.

- **200 OK**:
```json
{
  "status": "ok",
  "dependency": "postgresql",
  "detail": null
}
```
- **503 Service Unavailable**: Returned when PostgreSQL is unreachable.

### `GET /api/v1/health/redis`
Executes `PING` against Redis using `redis.asyncio`.

- **200 OK**:
```json
{
  "status": "ok",
  "dependency": "redis",
  "detail": null
}
```
- **503 Service Unavailable**: Returned when Redis is unreachable.

## Authentication Endpoints (`/api/v1/auth`)

- `POST /api/v1/auth/register` — Register a new `VIEWER` user (201).
- `POST /api/v1/auth/login` — Authenticate and issue access token + HttpOnly refresh cookie (200).
- `POST /api/v1/auth/refresh` — Rotate refresh token and issue new access token (200).
- `POST /api/v1/auth/logout` — Revoke current refresh session and clear cookies (200).
- `GET /api/v1/auth/me` — Return authenticated user's profile, roles, permissions, and company scope (200).
- `GET /api/v1/auth/sessions` — List current user's active refresh sessions (200).
- `POST /api/v1/auth/change-password` — Update password and revoke other active sessions (200).
- `POST /api/v1/auth/forgot-password` — Issue single-use expiring password reset token (200).
- `POST /api/v1/auth/reset-password` — Complete password reset using token (200).

## RBAC Endpoints (`/api/v1/rbac`)

- `GET /api/v1/rbac/roles` — List roles (`roles.read`).
- `POST /api/v1/rbac/users/{user_id}/roles` — Assign role to user (`roles.assign`; only `SUPER_ADMIN` may assign `SUPER_ADMIN`).
- `GET /api/v1/rbac/companies/{company_id}/scope-check` — Verify tenant scope access (`companies.read`).
- `GET /api/v1/rbac/admin/settings-check` — Verify settings permission (`settings.manage`).

## Company Intelligence Endpoints (`/api/v1/companies`)

- `GET /api/v1/companies/registry-sources` — List active configured commercial register sources (`registry_sources.read`).
- `GET /api/v1/companies/overview` — Company intelligence overview metrics (`companies.read`).
- `POST /api/v1/companies/discover` — Enqueue background `DiscoveryJob` (`companies.discover`, 202).
- `POST /api/v1/companies/search` — Synchronous preview search (`companies.discover`).
- `GET /api/v1/companies` — Paginated, filterable, tenant-scoped company list (`companies.read`).
- `GET /api/v1/companies/{company_id}` — Company detail & provenance (`companies.read`, tenant-scoped).
- `POST /api/v1/companies/{company_id}/refresh` — Refresh company from register (`companies.refresh`, tenant-scoped).
- `GET /api/v1/companies/discovery-jobs` — List discovery jobs (`companies.read`).
- `GET /api/v1/companies/discovery-jobs/{job_id}` — Discovery job status (`companies.read`).
- `GET /api/v1/companies/export` — CSV export of authorized companies (`companies.export`).

## Verification, Consent & Onboarding Endpoints (`/api/v1/companies/{company_id}`)

- `POST /verification/start`, `GET /verification`, `GET /verification/history`, `POST /verification/{verification_id}/review`
- `POST /representatives`, `GET /representatives`, `GET /representatives/{representative_id}`, `PATCH /representatives/{representative_id}`, `POST /representatives/{representative_id}/review`
- `POST /documents`, `GET /documents`, `GET /documents/{document_id}`, `POST /documents/{document_id}/review`, `POST /documents/{document_id}/access-url`, `GET /documents/{document_id}/download`
- `GET /authorization-templates`, `POST /authorizations`, `GET /authorizations`, `GET /authorizations/{authorization_id}`, `POST /authorizations/{authorization_id}/review`, `POST /authorizations/{authorization_id}/revoke`, `POST /authorizations/{authorization_id}/scopes/{scope_code}/revoke`
- `GET /consents`, `POST /consents/{consent_id}/withdraw`
- `POST /onboarding/start`, `GET /onboarding`, `PATCH /onboarding/checklist`, `POST /onboarding/complete`, `POST /activate`, `POST /lifecycle/suspend`, `POST /lifecycle/opt-out`, `GET /audit-logs`

## Domain, DNS & Email Endpoints (`/api/v1`)

- `GET /domain-providers`, `GET /email-providers`
- `POST /companies/{company_id}/domains`, `GET /companies/{company_id}/domains`, `GET /companies/{company_id}/domains/{domain_id}`, `POST /companies/{company_id}/domains/{domain_id}/disconnect`
- `POST /companies/{company_id}/domains/{domain_id}/ownership-verification`, `GET .../ownership-verification`, `POST .../ownership-verification/check`
- `GET /companies/{company_id}/domains/{domain_id}/provider-connections`, `POST .../provider-connections`, `POST .../provider-connections/{connection_id}/disconnect`
- `POST /companies/{company_id}/domains/{domain_id}/dns/sync`, `GET .../dns/records`, `POST .../dns/change-plans`, `GET .../dns/change-plans`, `POST .../dns/change-plans/{plan_id}/approve`, `POST .../execute`, `POST .../cancel`, `POST .../rollback`
- `POST /companies/{company_id}/domains/{domain_id}/email/configurations`, `GET .../email/configurations`, `POST .../email/configurations/{configuration_id}/verify`

## Indeed ATS Partner Endpoints (`/api/v1`)

- `GET /indeed/integration`, `GET /indeed/integration/status`, `POST /indeed/integration/health-check`, `GET /indeed/integration/capabilities`
- `GET /companies/{company_id}/indeed/employer`, `POST .../employer/mapping`, `GET .../employer/history`
- `PUT /companies/{company_id}/indeed/subscription`, `GET .../subscription`
- `PUT /companies/{company_id}/indeed/career-site`, `GET .../career-site`
- `POST /companies/{company_id}/indeed/eligibility/evaluate`, `GET .../eligibility`, `GET .../eligibility/history`
- `POST /companies/{company_id}/indeed/integration/request`, `GET .../integration`, `POST .../opt-out`, `POST .../disable`
- `GET /companies/{company_id}/indeed/sync/checkpoints`, `GET .../sync/events`, `POST .../sync/reconcile`


## Phase 7 Endpoints — AI Job Generation & Job Lifecycle

| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/job-generation/generate` | `jobs.create`, `jobs.generate` | Generate AI-drafted job with idempotency, validation, and v1 snapshot |
| `GET` | `/api/v1/job-generation/requests/{request_id}` | `jobs.read` | Inspect AI generation request status and metadata |
| `POST` | `/api/v1/jobs/{job_id}/regenerate` | `jobs.regenerate` | Regenerate job as a new immutable version |
| `GET` | `/api/v1/jobs` | `jobs.read` | List tenant-scoped jobs with status/search filters |
| `GET` | `/api/v1/jobs/{job_id}` | `jobs.read` | Fetch job detail, active version, and quality evaluation |
| `PATCH` | `/api/v1/jobs/{job_id}` | `jobs.update` | Apply manual edit (creates new immutable version) |
| `POST` | `/api/v1/jobs/{job_id}/validate` | `jobs.validate` | Re-run deterministic validation and quality scoring |
| `POST` | `/api/v1/jobs/{job_id}/archive` | `jobs.archive` | Archive job without deleting immutable history |
| `GET` | `/api/v1/jobs/{job_id}/versions` | `jobs.versions.read` | List immutable job versions |
| `GET` | `/api/v1/jobs/{job_id}/versions/{version_number}` | `jobs.versions.read` | Fetch a specific immutable job version |
| `GET` | `/api/v1/jobs/{job_id}/versions/diff` | `jobs.versions.read` | Diff two immutable versions (`from_version`, `to_version`) |
| `GET` | `/api/v1/jobs/{job_id}/quality` | `jobs.quality.read` | Fetch quality evaluation for current version |
| `POST` | `/api/v1/jobs/{job_id}/duplicate-check` | `jobs.read` | Check for potential duplicate jobs in the same company |


## Phase 8 Endpoints — Job Approvals & Controlled Publishing

| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/jobs/{job_id}/submit-approval` | `jobs.approvals.submit` | Submit exact job version for human approval |
| `GET` | `/api/v1/jobs/{job_id}/approvals` | `jobs.approvals.read` | List approvals for a job |
| `GET` | `/api/v1/approvals` | `jobs.approvals.read` | List tenant-scoped approval inbox |
| `GET` | `/api/v1/approvals/{approval_id}` | `jobs.approvals.read` | Get approval details |
| `POST` | `/api/v1/approvals/{approval_id}/assign` | `jobs.approvals.assign` | Assign reviewer to pending approval |
| `POST` | `/api/v1/approvals/{approval_id}/approve` | `jobs.approvals.approve` | Approve exact version (enforces separation of duties) |
| `POST` | `/api/v1/approvals/{approval_id}/reject` | `jobs.approvals.reject` | Reject submission with required reason |
| `POST` | `/api/v1/approvals/{approval_id}/request-changes` | `jobs.approvals.request_changes` | Request changes with required comment |
| `POST` | `/api/v1/approvals/{approval_id}/withdraw` | `jobs.approvals.submit` | Withdraw pending approval |
| `GET` | `/api/v1/approvals/{approval_id}/history` | `jobs.approvals.read` | Get append-only approval action history |
| `POST` | `/api/v1/jobs/{job_id}/publishing-eligibility` | `jobs.publishing.read` | Evaluate company, Indeed, and job publishing eligibility |
| `POST` | `/api/v1/jobs/{job_id}/publishing-requests` | `jobs.publishing.request` | Create & execute confirmed idempotent publishing request |
| `GET` | `/api/v1/publishing/requests` | `jobs.publishing.read` | List tenant-scoped publishing requests |
| `GET` | `/api/v1/publishing/requests/{request_id}` | `jobs.publishing.read` | Get publishing request details |
| `GET` | `/api/v1/jobs/{job_id}/publishing-status` | `jobs.publishing.read` | Get job publishing status, attempts, and events |
| `POST` | `/api/v1/publishing/requests/{request_id}/reconcile` | `jobs.publishing.reconcile` | Reconcile `PUBLISH_STATUS_UNKNOWN` request |
| `POST` | `/api/v1/jobs/{job_id}/expire` | `jobs.publishing.expire` | Expire a published job without deleting history |


## Phase 9 Endpoints — AI Job Modification, Remote Eligibility & Comparison

| Method | Path | Permission | Description |
|---|---|---|---|
| `POST` | `/api/v1/jobs/{job_id}/modifications` | `jobs.modifications.create` | Create AI modification or conversion proposal |
| `POST` | `/api/v1/jobs/{job_id}/optimize` | `jobs.modifications.create` | Create job-description optimization proposal |
| `GET` | `/api/v1/jobs/{job_id}/modifications` | `jobs.modifications.read` | List modification proposals for a job |
| `GET` | `/api/v1/modifications/{proposal_id}` | `jobs.modifications.read` | Get modification proposal details |
| `POST` | `/api/v1/modifications/{proposal_id}/regenerate` | `jobs.modifications.regenerate` | Regenerate proposal with updated instructions |
| `POST` | `/api/v1/modifications/{proposal_id}/accept` | `jobs.modifications.accept` | Accept proposal into new immutable `NEEDS_REVIEW` version |
| `POST` | `/api/v1/modifications/{proposal_id}/reject` | `jobs.modifications.reject` | Reject proposal with required reason |
| `POST` | `/api/v1/modifications/{proposal_id}/cancel` | `jobs.modifications.cancel` | Cancel proposal |
| `GET` | `/api/v1/modifications/{proposal_id}/history` | `jobs.modifications.read` | Get append-only proposal action history |
| `POST` | `/api/v1/jobs/{job_id}/remote-eligibility` | `jobs.remote_eligibility.evaluate` | Evaluate remote/hybrid conversion eligibility |
| `GET` | `/api/v1/jobs/{job_id}/remote-eligibility` | `jobs.remote_eligibility.read` | List remote eligibility evaluation history |
| `GET` | `/api/v1/jobs/{job_id}/compare` | `jobs.versions.compare` | Compare two immutable job versions |


## Phase 10 Endpoints — Automation Orchestration Engine

- **Workflows**: `POST /api/v1/automation/workflows`, `GET /api/v1/automation/workflows`, `GET /api/v1/automation/workflows/{workflow_id}`, `PUT /api/v1/automation/workflows/{workflow_id}`, `POST /api/v1/automation/workflows/{workflow_id}/activate`, `/pause`, `/archive`
- **Executions**: `POST /api/v1/automation/workflows/{workflow_id}/execute`, `GET /api/v1/automation/executions`, `GET /api/v1/automation/executions/{execution_id}`, `GET /api/v1/automation/executions/{execution_id}/steps`, `POST /api/v1/automation/executions/{execution_id}/pause`, `/resume`, `/cancel`, `/retry`
- **Approvals**: `GET /api/v1/automation/approvals`, `GET /api/v1/automation/approvals/{approval_id}`, `POST /api/v1/automation/approvals/{approval_id}/approve`, `/reject`
- **Schedules**: `POST /api/v1/automation/schedules`, `GET /api/v1/automation/schedules`, `PUT /api/v1/automation/schedules/{schedule_id}`, `POST /api/v1/automation/schedules/{schedule_id}/pause`, `/resume`, `DELETE /api/v1/automation/schedules/{schedule_id}`
- **Monitoring**: `GET /api/v1/automation/monitoring/overview`, `/failures`, `/events`, `/health`


## Phase 11 — Analytics, Monitoring & Reporting Endpoints

- `GET /api/v1/analytics/overview` (`analytics.platform.read`)
- `GET /api/v1/analytics/companies/compare` (`analytics.company.read`)
- `GET /api/v1/analytics/companies/{company_id}` (`analytics.company.read` + tenant scope)
- `GET /api/v1/analytics/jobs` (`analytics.jobs.read`)
- `GET /api/v1/analytics/publishing` (`analytics.publishing.read`)
- `GET /api/v1/analytics/ai` (`analytics.ai.read`)
- `GET /api/v1/analytics/modifications` (`analytics.jobs.read`)
- `GET /api/v1/analytics/automation` (`analytics.automation.read`)
- `GET /api/v1/monitoring/health` (`analytics.system.read`)
- `GET /api/v1/monitoring/alerts` (`analytics.alerts.read`)
- `POST /api/v1/monitoring/alerts/evaluate` (`analytics.alerts.manage`)
- `POST /api/v1/monitoring/alerts/{alert_id}/acknowledge` (`analytics.alerts.manage`)
- `POST /api/v1/monitoring/alerts/{alert_id}/resolve` (`analytics.alerts.manage`)
- `GET /api/v1/reports` (`analytics.reports.read`)
- `POST /api/v1/reports/generate` (`analytics.reports.create`)
- `GET /api/v1/reports/{execution_id}/download` (`analytics.reports.export`)
- `GET /api/v1/reports/schedules` (`analytics.reports.read`)
- `POST /api/v1/reports/schedules` (`analytics.reports.schedule`)


## Phase 12 — API Security & Headers

- Every response includes `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
- In `ENVIRONMENT=production`, `Strict-Transport-Security` is added and `/api/docs`, `/api/redoc`, and `/api/openapi.json` are disabled unless `EXPOSE_API_DOCS=true`.
- Requests exceeding `MAX_REQUEST_BODY_BYTES` are rejected with HTTP `413`.
- Authentication endpoints (`/api/v1/auth/register`, `/login`, `/forgot-password`, `/reset-password`) enforce sliding-window rate limits (`429`).
- `/api/v1/health/database` and `/api/v1/health/redis` return sanitized `503` details without leaking internal connection strings.
