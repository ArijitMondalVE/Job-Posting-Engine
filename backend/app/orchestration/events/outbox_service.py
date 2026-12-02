"""Transactional outbox and idempotent workflow event dispatcher."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orchestration import OutboxEvent, WorkflowEvent


async def record_outbox_event(
    db: AsyncSession,
    *,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    company_id: uuid.UUID | None,
    payload: dict[str, Any],
    correlation_id: str,
    idempotency_key: str,
) -> tuple[WorkflowEvent, OutboxEvent, bool]:
    """Write WorkflowEvent and OutboxEvent atomically inside the caller's DB transaction."""
    existing = (
        await db.execute(
            select(WorkflowEvent).where(
                WorkflowEvent.idempotency_key == idempotency_key
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        outbox = (
            await db.execute(
                select(OutboxEvent).where(
                    OutboxEvent.idempotency_key == idempotency_key
                )
            )
        ).scalar_one()
        return existing, outbox, True

    wf_event = WorkflowEvent(
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        company_id=company_id,
        payload=payload,
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
        processing_status="PENDING",
    )
    outbox = OutboxEvent(
        event_type=event_type,
        payload=payload,
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
        status="PENDING",
    )
    db.add(wf_event)
    db.add(outbox)
    await db.flush()
    return wf_event, outbox, False


async def dispatch_pending_outbox_events(
    db: AsyncSession, *, batch_size: int = 50
) -> int:
    """Mark pending outbox events as DISPATCHED and corresponding WorkflowEvents as PROCESSED."""
    pending = (
        await db.execute(
            select(OutboxEvent)
            .where(OutboxEvent.status == "PENDING")
            .order_by(OutboxEvent.created_at.asc())
            .limit(batch_size)
        )
    ).scalars().all()

    now = datetime.now(UTC)
    dispatched = 0
    for item in pending:
        item.status = "DISPATCHED"
        item.dispatched_at = now
        wf_ev = (
            await db.execute(
                select(WorkflowEvent).where(
                    WorkflowEvent.idempotency_key == item.idempotency_key
                )
            )
        ).scalar_one_or_none()
        if wf_ev is not None:
            wf_ev.processing_status = "PROCESSED"
            wf_ev.processed_at = now
        dispatched += 1

    await db.commit()
    return dispatched
