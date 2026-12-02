# User Manual — Automated Company & Indeed Job Posting Engine

## 1. Getting Started

### 1.1 Creating an Account
1. Open the application (`/register`).
2. Enter your **Full Name**, **Email**, and a **Password** (minimum 8 characters containing both letters and numbers).
3. Click **Create Account**.
4. New self-registered accounts are created with the **VIEWER** role by default. To access elevated workflows, ask a `SUPER_ADMIN` to assign a role (`OPERATIONS_MANAGER`, `JOB_MANAGER`, or `COMPANY_REPRESENTATIVE`) and, if needed, company scope.

### 1.2 Signing In & Password Recovery
- **Sign In (`/login`)**: Enter your registered email and password.
- **Forgot Password (`/forgot-password`)**: Enter your email to request a single-use password reset token, then complete the reset on `/reset-password`.
- **Profile & Active Sessions (`/profile`)**: View your active roles/permissions, change your password, or review active sessions.

### 1.3 Roles & Permissions Summary
| Role | Primary Responsibilities |
|---|---|
| `VIEWER` | Read-only access to permitted companies, jobs, and basic analytics. |
| `COMPANY_REPRESENTATIVE` | Manage assigned companies: upload verification docs, grant/revoke authorization, verify domains, draft jobs, and export scoped company reports. |
| `JOB_MANAGER` | Discover companies, create/generate/modify jobs, submit jobs for approval, and manage job workflows. |
| `OPERATIONS_MANAGER` | Review/approve jobs, manage DNS execution, Indeed integrations, automation workflows (`/automation`), system alerts, and platform analytics. |
| `SUPER_ADMIN` | Full platform administration, role assignment, and `/settings`. |

---

## 2. Dashboard (`/`)

After signing in, the **Dashboard** displays:
- **6-Stage Operating Pipeline**: `1. Discover & Verify` -> `2. Provision DNS` -> `3. AI Draft & QA` -> `4. Human Approval` -> `5. Indeed Sync` -> `6. Orchestrate & Monitor`.
- **Status Cards**: API Gateway status/environment, your active RBAC role & permission count, and active safety gates.
- **Authorized Workspaces**: Quick-launch cards filtered automatically to the modules your role is permitted to access.

---

## 3. Companies & Onboarding (`/companies`)

1. **Discover Companies**: Search configured commercial registers (e.g., UK Companies House) to import and deduplicate company records.
2. **Verification & Documents**: Upload supporting verification documents (`PDF`, `PNG`, `JPEG`, up to 10 MB). Documents are stored privately and accessed via time-limited signed URLs.
3. **Consent & Authorization**: Record explicit written company authorization before any domain mutation or Indeed publishing can occur.
4. **Export**: Export authorized company lists to CSV (available to permitted roles).

---

## 4. Domains, DNS & Email (`/domains`)

1. **Add & Verify Domain**: Enter a valid public domain (local/private hosts are blocked) and issue a **TXT verification challenge**.
2. **Create DNS Change Plan**: Generate proposed DNS records (`TXT`, `MX`, `SPF`, `DKIM`, `DMARC`).
3. **Approve & Execute**: Review the plan, confirm any destructive changes, and execute via the configured DNS adapter.
4. **Rollback**: If a DNS change causes an issue, use the stored rollback plan to revert records safely.

---

## 5. Employer Integrations (`/integrations`)

1. **Indeed Partner Status & Employer Mapping**: Link verified, consented companies to their Indeed employer identifiers.
2. **Eligibility & Career-Site Readiness**: Run eligibility and career-site readiness checks before creating publishing requests.
3. **Opt-Out Management**: Record or inspect company opt-outs; opted-out companies are automatically blocked from Indeed publishing.

---

## 6. Job Management & AI Job Editor (`/jobs`, `/ai-editor`)

1. **Drafting Jobs (`/ai-editor`)**: Select an authorized company, enter role requirements, and generate a structured job draft.
2. **Safety & Quality Checks**:
   - Prompts are sanitized against injection.
   - The AI validator blocks hallucinated salaries, benefits, or remote claims lacking source evidence.
   - Each draft receives a deterministic **Quality Score** and duplicate check.
3. **Immutable Versions (`/jobs`)**: Every edit or generation creates a numbered, immutable job version.

---

## 7. Job Modifications & Remote Eligibility (`/modifications`)

1. **Create Modification Proposal**: Propose targeted updates to an existing job (e.g., role clarity, remote/hybrid conversion).
2. **Remote / Hybrid Eligibility**: Evaluate policy evidence before marking a role `REMOTE` or `HYBRID`.
3. **Provenance & Version Diff**: Inspect side-by-side diffs and provenance flags. Accepting a material change creates a new immutable version and requires **fresh human approval** (prior approval never carries over automatically).

---

## 8. Human Approvals (`/approvals`)

1. Review submitted job versions, quality scores, and compliance warnings.
2. **Separation of Duties**: You cannot approve a job version that you submitted or modified.
3. Choose **Approve**, **Request Changes**, or **Reject** with reviewer notes.

---

## 9. Controlled Publishing (`/publishing`)

1. Select an **Approved** job version for an eligible, consented company.
2. Create a publishing request and complete the **explicit confirmation dialog**.
3. *(Safety Default)*: While `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and `PUBLISHING_PROVIDER=mock`, dispatches run safely against the mock publisher without mutating live Indeed.
4. **Reconciliation**: If a dispatch returns `PUBLISH_STATUS_UNKNOWN`, click **Reconcile** rather than creating a second request—idempotency keys prevent duplicate postings.

---

## 10. Automation Orchestration (`/automation`)

*(Requires `OPERATIONS_MANAGER` or `SUPER_ADMIN` role.)*

1. **Workflows**: View, activate, pause, or trigger multi-step DAG workflows.
2. **Human Checkpoints**: Workflows pause automatically at approval steps until a reviewer acts in `/approvals`.
3. **Recovery & Dead Letters**: Inspect step runs, bounded retries, and unresolved dead-letter items.

---

## 11. Analytics, Monitoring & CSV Reports (`/analytics`)

- **Overview Tab**: Platform KPIs (paid/total companies, jobs generated, confirmed published jobs, average AI quality score, and `PUBLISH_STATUS_UNKNOWN` counts).
- **Health Tab**: Live status (`HEALTHY`, `DEGRADED`, `UNAVAILABLE`, `UNKNOWN`) for Database, Redis, and Queues.
- **Alerts Tab**: View deduplicated operational alerts and **Acknowledge** or **Resolve** them (requires `analytics.alerts.manage`).
- **Reports Tab**: Select a report type (`COMPANY_PERFORMANCE`, `JOB_GENERATION`, `JOB_PUBLISHING`, `AI_QUALITY`, `JOB_MODIFICATION`, `REMOTE_ELIGIBILITY`, `AUTOMATION_EXECUTION`), generate a CSV, and download it. Cross-company reports are restricted to authorized global roles.

---

## 12. Common Troubleshooting

| Symptom | Cause & Resolution |
|---|---|
| First request after inactivity takes 25–50s | Free-tier cloud hosting (Render/NeonDB) cold start. Wait for the request to finish and retry if needed. |
| Logged out immediately after page refresh | Ensure `COOKIE_SECURE=true` and `COOKIE_SAMESITE=none` are set on the backend when frontend and backend are on different domains (e.g., Vercel + Render). |
| Sidebar item missing | Your current role lacks the required permission. Ask a `SUPER_ADMIN` to assign the appropriate role. |
| Redis shows `unavailable` in Health | No Redis server is connected; synchronous UI/API features continue working, while async Celery tasks require Redis. |
