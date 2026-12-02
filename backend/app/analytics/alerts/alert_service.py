"""Deduplicated operational alerting engine with append-only lifecycle history."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import SystemAlert, SystemAlertHistory
from app.models.orchestration import OutboxEvent, WorkflowExecution
from app.models.publishing import JobPublishingRequest
from app.services.audit_service import record_audit_event


def compute_alert_fingerprint(
    alert_type: str, company_id: uuid.UUID | None = None, source_id: str | None = None
) -> str:
    raw = f"{alert_type}:{company_id or 'global'}:{source_id or 'none'}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


async def raise_or_deduplicate_alert(
    db: AsyncSession,
    *,
    alert_type: str,
    severity: str,
    title: str,
    description: str,
    company_id: uuid.UUID | None = None,
    source_type: str | None = None,
    source_id: str | None = None,
    correlation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> tuple[SystemAlert, bool]:
    """Create an OPEN alert or increment occurrence_count if fingerprint is active."""
    fp = compute_alert_fingerprint(alert_type, company_id, source_id)
    existing = (
        await db.execute(
            select(SystemAlert).where(SystemAlert.fingerprint == fp)
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if existing is not None:
        existing.occurrence_count += 1
        existing.last_occurred_at = now
        if existing.status == "RESOLVED":
            prev = existing.status
            existing.status = "OPEN"
            existing.resolved_at = None
            existing.resolved_by = None
            db.add(
                SystemAlertHistory(
                    alert_id=existing.id,
                    previous_status=prev,
                    new_status="OPEN",
                    comment="Alert recurred.",
                )
            )
        await db.commit()
        await db.refresh(existing)
        return existing, True

    alert = SystemAlert(
        fingerprint=fp,
        alert_type=alert_type,
        severity=severity,
        status="OPEN",
        title=title,
        description=description,
        company_id=company_id,
        source_type=source_type,
        source_id=source_id,
        correlation_id=correlation_id,
        first_occurred_at=now,
        last_occurred_at=now,
        occurrence_count=1,
        alert_metadata=metadata or {},
    )
    db.add(alert)
    await db.flush()
    db.add(
        SystemAlertHistory(
            alert_id=alert.id,
            previous_status=None,
            new_status="OPEN",
            comment="Alert opened.",
        )
    )
    await db.commit()
    await db.refresh(alert)
    return alert, False


async def transition_alert_status(
    db: AsyncSession,
    *,
    alert: SystemAlert,
    target_status: str,  # ACKNOWLEDGED | RESOLVED
    actor_user_id: uuid.UUID,
    comment: str | None = None,
) -> SystemAlert:
    prev = alert.status
    now = datetime.now(UTC)
    alert.status = target_status
    if target_status == "ACKNOWLEDGED":
        alert.acknowledged_by = actor_user_id
        alert.acknowledged_at = now
    elif target_status == "RESOLVED":
        alert.resolved_by = actor_user_id
        alert.resolved_at = now

    db.add(
        SystemAlertHistory(
            alert_id=alert.id,
            actor_id=actor_user_id,
            previous_status=prev,
            new_status=target_status,
            comment=comment,
        )
    )
    await record_audit_event(
        db,
        action=f"analytics.alert.{target_status.lower()}",
        resource_type="system_alert",
        actor_user_id=actor_user_id,
        resource_id=str(alert.id),
        metadata={"previous_status": prev, "new_status": target_status},
    )
    await db.commit()
    await db.refresh(alert)
    return alert


async def evaluate_operational_alerts(db: AsyncSession) -> list[str]:
    """Scan authoritative tables and raise deduplicated operational alerts."""
    triggered_ids: list[str] = []

    unknown_pub = int(
        (
            await db.execute(
                select(func.count(JobPublishingRequest.id)).where(
                    JobPublishingRequest.request_status == "PUBLISH_STATUS_UNKNOWN"
                )
            )
        ).scalar_one()
    )
    if unknown_pub > 0:
        alert, _ = await raise_or_deduplicate_alert(
            db,
            alert_type="PUBLISHING_RECONCILIATION_BACKLOG",
            severity="WARNING",
            title="Publishing reconciliation backlog detected",
            description=f"{unknown_pub} publishing request(s) remain in PUBLISH_STATUS_UNKNOWN.",
            source_type="job_publishing_requests",
            source_id="global",
            metadata={"count": unknown_pub},
        )
        triggered_ids.append(str(alert.id))

    stuck_wf = int(
        (
            await db.execute(
                select(func.count(WorkflowExecution.id)).where(
                    WorkflowExecution.status == "RUNNING",
                    WorkflowExecution.worker_lease_expires_at.is_not(None),
                    WorkflowExecution.worker_lease_expires_at < datetime.now(UTC),
                )
            )
        ).scalar_one()
    )
    if stuck_wf > 0:
        alert, _ = await raise_or_deduplicate_alert(
            db,
            alert_type="EXPIRED_WORKER_LEASES",
            severity="ERROR",
            title="Expired workflow worker leases detected",
            description=f"{stuck_wf} running workflow(s) have expired leases.",
            source_type="workflow_executions",
            source_id="global",
            metadata={"count": stuck_wf},
        )
        triggered_ids.append(str(alert.id))

    failed_outbox = int(
        (
            await db.execute(
                select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "FAILED")
            )
        ).scalar_one()
    )
    if failed_outbox > 0:
        alert, _ = await raise_or_deduplicate_alert(
            db,
            alert_type="FAILED_OUTBOX_DELIVERY",
            severity="ERROR",
            title="Outbox event delivery failures",
            description=f"{failed_outbox} outbox event(s) failed delivery.",
            source_type="outbox_events",
            source_id="global",
            metadata={"count": failed_outbox},
        )
        triggered_ids.append(str(alert.id))

    return triggered_ids
