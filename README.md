# Automated Company & Indeed Job Posting Engine

Production-ready Phase 1 foundation for managing 100–500 verified third-party client companies, company-owned domains, authorized Indeed ATS integrations, AI-assisted job descriptions, and automated job publishing workflows.

## Architecture Overview

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, React Router, TanStack Query, Zustand, Axios, Vitest + React Testing Library.
- **Backend (`backend/`)**: Python 3.12+, FastAPI, SQLAlchemy 2 (async), Pydantic v2, Alembic, Celery, Redis.
- **Infrastructure (`infrastructure/`, `docker-compose.yml`)**: Dockerfiles, Docker Compose for local development, and production overrides without exposed DB/Redis ports.
- **Documentation (`docs/`)**: Architecture, database schema, API specification, and Windows 11 PowerShell setup guide.

## Quick Start (Docker Compose)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API Docs: `http://localhost:8000/api/docs`
- Health Check: `http://localhost:8000/api/v1/health`

For local non-Docker development on Windows 11 using PowerShell and `uv`, see [docs/DEVELOPMENT_SETUP.md](docs/DEVELOPMENT_SETUP.md).
For authentication, RBAC, and `SUPER_ADMIN` setup, see [docs/AUTHENTICATION_AND_RBAC.md](docs/AUTHENTICATION_AND_RBAC.md).
For company intelligence and commercial register integrations, see [docs/COMPANY_INTELLIGENCE.md](docs/COMPANY_INTELLIGENCE.md).
For company verification, consent, and onboarding, see [docs/COMPANY_VERIFICATION_AND_ONBOARDING.md](docs/COMPANY_VERIFICATION_AND_ONBOARDING.md).
For domain, DNS, and business email provisioning, see [docs/DOMAIN_DNS_EMAIL_PROVISIONING.md](docs/DOMAIN_DNS_EMAIL_PROVISIONING.md).
For Indeed ATS Partner integration and eligibility, see [docs/INDEED_ATS_PARTNER_INTEGRATION.md](docs/INDEED_ATS_PARTNER_INTEGRATION.md) and [docs/INDEED_PARTNER_ELIGIBILITY.md](docs/INDEED_PARTNER_ELIGIBILITY.md).


## Phase 7: AI-Powered Job Generation Engine

- **Provider Abstraction**: `MockAIProvider` (default offline deterministic mode via `AI_PROVIDER=mock`) and `OpenAIProvider` (`AI_PROVIDER=openai`).
- **Safety & Provenance**: Prompt-injection sanitization, token-budget enforcement, anti-hallucination checks (`UNVERIFIED_SALARY`, `UNVERIFIED_BENEFITS`, `UNVERIFIED_REMOTE_ELIGIBILITY`), and biased/placeholder language detection.
- **Deterministic Quality Scoring**: 100-point rubric across 7 criteria (`docs/JOB_QUALITY_SCORING.md`).
- **Immutable Versioning & Tenant Isolation**: Every AI generation, regeneration, and manual edit creates an immutable `JobGenerationVersion` with RBAC + `enforce_company_scope()` tenant isolation.
- **Frontend Workspace**: `AIJobEditorPage` (`/ai-editor`) and `JobManagementPage` (`/jobs`). Indeed publishing remains disabled in Phase 7.


## Phase 8: Job Approval & Controlled Publishing Workflow

- **Human Approval Workflow**: Immutable version-bound approvals (`JobApproval`, `JobApprovalAction`) with configurable separation of duties (`APPROVAL_REQUIRE_SEPARATION_OF_DUTIES=true`) and append-only review history.
- **Publishing Eligibility Engine**: Combines Phase 6 Indeed eligibility with exact-version approval, validation, quality threshold (`PUBLISHING_MIN_QUALITY_SCORE`), and duplicate protection.
- **Controlled Publishing Abstraction**: `MockPublishingProvider` (`PUBLISHING_PROVIDER=mock`) for offline simulation and `IndeedPublishingProvider` gated behind `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and partner approval checks.
- **Ambiguous Outcome Reconciliation**: `PUBLISH_STATUS_UNKNOWN` tracking and safe reconciliation (`POST /api/v1/publishing/requests/{id}/reconcile`) + `job_publishing` Celery queue.
- **Frontend Workspaces**: Approval Inbox (`/approvals`) and Controlled Publishing Workspace (`/publishing`).


## Phase 9: AI-Powered Job Modification & Remote/Hybrid Conversion

- **Modification Proposals**: `JobModificationProposal` and append-only `JobModificationAction` (`backend/app/services/job_modification/`).
- **Remote/Hybrid Eligibility Engine**: Deterministic 4-dimension evaluation (`ELIGIBLE`, `INELIGIBLE`, `REQUIRES_REVIEW`, `INSUFFICIENT_INFORMATION`).
- **Version Comparison**: Deterministic side-by-side diff and material-change detection (`JobVersionComparison`).
- **Phase 8 Integration**: Accepting a proposal creates a new immutable `JobGenerationVersion` (`NEEDS_REVIEW`) requiring Phase 8 human approval before controlled publishing.
- **Frontend Workspace**: `JobModificationsPage` (`/modifications`).


## Phase 10: Automation Orchestration Engine

- **Workflow Definitions & Executions**: Immutable versioned `WorkflowDefinition` DAGs, `WorkflowExecution` with DB worker leases, `WorkflowStepExecution`, and `WorkflowApproval` checkpoints (`backend/app/orchestration/`).
- **Transactional Outbox & Scheduling**: `OutboxEvent`, `WorkflowEvent`, and DB-backed `WorkflowSchedule` (`ONE_TIME` / `RECURRING`).
- **Celery Queues**: `orchestration`, `orchestration_events`, `orchestration_scheduled`, `orchestration_recovery`.
- **Frontend Control Center**: `AutomationPage` (`/automation`) with Workflow Builder/Library, Execution Monitor & Step Timeline, Approval Checkpoints, and Schedule Manager.


## Phase 11 — Analytics & Monitoring Engine

- **Analytics Aggregations**: Platform overview, company analytics & comparison, job & AI quality metrics, publishing & Indeed sync metrics, modification/remote/hybrid eligibility, and automation workflow analytics.
- **System Health & Alerting**: Subsystem health checks (`HEALTHY`, `DEGRADED`, `UNAVAILABLE`, `UNKNOWN`) and deduplicated operational alerts with acknowledge/resolve audit history.
- **CSV & Scheduled Reporting**: On-demand CSV report generation/download and recurring scheduled report definitions (`DAILY`, `WEEKLY`, `MONTHLY`).
- **Documentation**: See [ANALYTICS_ARCHITECTURE.md](docs/ANALYTICS_ARCHITECTURE.md), [ANALYTICS_METRIC_DEFINITIONS.md](docs/ANALYTICS_METRIC_DEFINITIONS.md), [SYSTEM_MONITORING.md](docs/SYSTEM_MONITORING.md), and [ALERTING_AND_REPORTING.md](docs/ALERTING_AND_REPORTING.md).


## Phase 12 — Security, Testing & Production Deployment

- **Security Audit & Hardening**: See [PHASE_12_SECURITY_AUDIT.md](docs/PHASE_12_SECURITY_AUDIT.md) and [SECURITY_HARDENING.md](docs/SECURITY_HARDENING.md).
- **Deployment & Operations**: See [PRODUCTION_DEPLOYMENT_GUIDE.md](docs/PRODUCTION_DEPLOYMENT_GUIDE.md), [ENVIRONMENT_CONFIGURATION.md](docs/ENVIRONMENT_CONFIGURATION.md), [DATABASE_MIGRATION_GUIDE.md](docs/DATABASE_MIGRATION_GUIDE.md), [BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md), [INCIDENT_RESPONSE.md](docs/INCIDENT_RESPONSE.md), [ROLLBACK_PROCEDURE.md](docs/ROLLBACK_PROCEDURE.md), [END_TO_END_TESTING.md](docs/END_TO_END_TESTING.md), and [PRODUCTION_READINESS_CHECKLIST.md](docs/PRODUCTION_READINESS_CHECKLIST.md).
