"""Workflow definition creation, immutable versioning, and lifecycle management."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.orchestration import WorkflowDefinition, WorkflowStepDefinition
from app.orchestration.engine.dependency_resolver import validate_step_dag
from app.orchestration.engine.state_machine import (
    WORKFLOW_TYPES,
    transition_definition_status,
)
from app.orchestration.executors.handler_registry import validate_handler_type
from app.services.audit_service import record_audit_event


class WorkflowDefinitionError(ValueError):
    """Domain error for workflow definition management."""

    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _validate_steps_payload(steps: list[dict[str, Any]]) -> None:
    if not steps:
        raise WorkflowDefinitionError("A workflow must define at least one step.")
    for step in steps:
        validate_handler_type(step["handler_type"])
    validate_step_dag(steps)


async def create_workflow_definition(
    db: AsyncSession,
    *,
    name: str,
    slug: str,
    description: str | None,
    workflow_type: str,
    trigger_type: str,
    configuration: dict[str, Any],
    steps: list[dict[str, Any]],
    actor_user_id: uuid.UUID,
) -> WorkflowDefinition:
    if workflow_type not in WORKFLOW_TYPES:
        raise WorkflowDefinitionError(f"Unsupported workflow_type: {workflow_type}")
    _validate_steps_payload(steps)

    max_ver = (
        await db.execute(
            select(func.max(WorkflowDefinition.version)).where(
                WorkflowDefinition.slug == slug
            )
        )
    ).scalar_one_or_none()
    next_ver = (max_ver or 0) + 1

    wf = WorkflowDefinition(
        name=name,
        slug=slug,
        description=description,
        workflow_type=workflow_type,
        version=next_ver,
        status="DRAFT",
        configuration=configuration,
        trigger_type=trigger_type,
        created_by=actor_user_id,
    )
    db.add(wf)
    await db.flush()

    for idx, s in enumerate(steps, start=1):
        db.add(
            WorkflowStepDefinition(
                workflow_definition_id=wf.id,
                step_key=s["step_key"],
                name=s["name"],
                description=s.get("description"),
                handler_type=s["handler_type"],
                configuration=s.get("configuration") or {},
                dependencies=s.get("dependencies") or [],
                execution_order=s.get("execution_order", idx),
                timeout_seconds=s.get("timeout_seconds", 120),
                retry_policy=s.get("retry_policy") or {},
                is_required=s.get("is_required", True),
                requires_human_approval=s.get("requires_human_approval", False),
            )
        )

    await record_audit_event(
        db,
        action="automation.workflow.created",
        resource_type="workflow_definition",
        actor_user_id=actor_user_id,
        resource_id=str(wf.id),
        metadata={"slug": slug, "version": next_ver, "workflow_type": workflow_type},
    )
    await db.commit()
    return await get_workflow_definition(db, wf.id)  # type: ignore[return-value]


async def get_workflow_definition(
    db: AsyncSession, workflow_id: uuid.UUID
) -> WorkflowDefinition | None:
    stmt = (
        select(WorkflowDefinition)
        .options(selectinload(WorkflowDefinition.steps))
        .where(WorkflowDefinition.id == workflow_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def update_workflow_definition_version(
    db: AsyncSession,
    *,
    existing: WorkflowDefinition,
    name: str,
    description: str | None,
    trigger_type: str,
    configuration: dict[str, Any],
    steps: list[dict[str, Any]],
    actor_user_id: uuid.UUID,
) -> WorkflowDefinition:
    """Create a new immutable version of the workflow definition without mutating existing runs."""
    return await create_workflow_definition(
        db,
        name=name,
        slug=existing.slug,
        description=description,
        workflow_type=existing.workflow_type,
        trigger_type=trigger_type,
        configuration=configuration,
        steps=steps,
        actor_user_id=actor_user_id,
    )


async def change_workflow_definition_status(
    db: AsyncSession,
    *,
    wf: WorkflowDefinition,
    target_status: str,
    actor_user_id: uuid.UUID,
) -> WorkflowDefinition:
    if target_status == "ACTIVE":
        _validate_steps_payload(
            [
                {
                    "step_key": s.step_key,
                    "handler_type": s.handler_type,
                    "dependencies": s.dependencies,
                }
                for s in wf.steps
            ]
        )
    wf.status = transition_definition_status(wf.status, target_status)
    await record_audit_event(
        db,
        action=f"automation.workflow.{target_status.lower()}",
        resource_type="workflow_definition",
        actor_user_id=actor_user_id,
        resource_id=str(wf.id),
        metadata={"slug": wf.slug, "version": wf.version},
    )
    await db.commit()
    return await get_workflow_definition(db, wf.id)  # type: ignore[return-value]
