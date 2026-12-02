# Automation Orchestration Architecture (Phase 10)

## Core Principle
The Automation Orchestration Engine (`backend/app/orchestration/`) coordinates when and in what order existing Phases 3–9 services execute. It never duplicates company verification, domain provisioning, job generation, Phase 8 approval/publishing, or Phase 9 modification logic.

## Subsystems
- **Workflow Definitions & Versioning** (`services/workflow_service.py`): Immutable versioned `WorkflowDefinition` and `WorkflowStepDefinition` DAGs.
- **Execution Engine** (`engine/execution_engine.py`): Idempotent `WorkflowExecution` runs, atomic DB worker leases (`worker_lease_owner`, `worker_lease_expires_at`), dependency-ready step execution, and `WorkflowApproval` checkpoints.
- **Step Handler Registry** (`executors/handler_registry.py`): Explicit allowlisted registry of 17 handler types; prohibits arbitrary Python `eval` or shell execution.
- **Transactional Outbox** (`events/outbox_service.py`): Atomic `WorkflowEvent` + `OutboxEvent` persistence.
- **Scheduler** (`scheduling/scheduler_service.py`): PostgreSQL-backed one-time and recurring schedules.
- **Recovery & Monitoring** (`recovery/recovery_manager.py`, `monitoring/monitoring_service.py`): Lease recovery, due retries, Phase 8 reconciliation delegation, and operational metrics.
