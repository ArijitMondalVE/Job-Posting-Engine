# Workflow Definition Guide (Phase 10)

## Creating & Activating a Workflow
1. `POST /api/v1/automation/workflows` creates a `DRAFT` definition (`version=1`) with validated DAG dependencies (`validate_step_dag`) and registered `handler_type` values.
2. `PUT /api/v1/automation/workflows/{id}` creates a new immutable version (`version=N+1`) without altering in-flight executions on prior versions.
3. `POST /api/v1/automation/workflows/{id}/activate` validates the DAG and transitions status to `ACTIVE`.
4. `POST /api/v1/automation/workflows/{id}/pause` or `/archive` controls lifecycle.

## Supported Workflow Categories
`COMPANY_ONBOARDING`, `DOMAIN_PROVISIONING`, `JOB_GENERATION`, `JOB_MODIFICATION`, `CONTROLLED_PUBLISHING`, `SCHEDULED_MAINTENANCE`.
