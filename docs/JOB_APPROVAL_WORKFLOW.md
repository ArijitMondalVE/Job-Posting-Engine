# Job Approval Workflow (Phase 8)

## Core Principle
AI generation, validation, human approval, and publishing are four distinct operations. Approving a job version never automatically triggers publishing.

## Immutable Version Binding
- `JobApproval` (`job_approvals`) references an exact `JobGenerationVersion.id`.
- Approving version `v1` approves **only** `v1`. If a user edits or regenerates the job into `v2`, `v1` remains historically approved while `v2` returns to `NEEDS_REVIEW`/`GENERATED` and cannot be published using `v1`'s approval.
- `JobApprovalAction` (`job_approval_actions`) maintains an append-only audit trail (`SUBMITTED`, `ASSIGNED`, `APPROVED`, `REJECTED`, `CHANGES_REQUESTED`, `WITHDRAWN`).

## Separation of Duties
- Controlled by `APPROVAL_REQUIRE_SEPARATION_OF_DUTIES` (default `true`).
- The submitting user (`submitted_by`) cannot approve their own submission — enforced on the backend (`HTTP 403`) even for `SUPER_ADMIN`.
- Rejections and `CHANGES_REQUESTED` decisions require a non-empty reviewer comment.


## Phase 9 Modification Integration
- Accepted AI modification proposals create a new immutable `JobGenerationVersion` (`NEEDS_REVIEW`) and never inherit approval from an older version.
