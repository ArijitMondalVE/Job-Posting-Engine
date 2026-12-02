# Workflow Execution Lifecycle (Phase 10)

## Execution States
`PENDING`, `QUEUED`, `RUNNING`, `WAITING_FOR_APPROVAL`, `PAUSED`, `RETRY_WAIT`, `COMPLETED`, `COMPLETED_WITH_WARNINGS`, `FAILED`, `CANCELLED`, `TIMED_OUT`, `NEEDS_RECONCILIATION`.

## Step States
`PENDING`, `READY`, `RUNNING`, `WAITING_FOR_APPROVAL`, `RETRY_WAIT`, `SUCCEEDED`, `SKIPPED`, `FAILED`, `CANCELLED`, `TIMED_OUT`, `UNKNOWN`.

## Human Approval Checkpoints
- Steps with `requires_human_approval=True` pause the execution in `WAITING_FOR_APPROVAL` and create a `WorkflowApproval`.
- Phase 8 `JobApproval` remains authoritative for job publishing approvals.
- `WorkflowApproval` enforces separation of duties (`requested_by != decided_by`).
