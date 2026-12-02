"""Server-side CSV report generation, export auditing, and scheduled reports."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.aggregations.metrics_service import (
    get_automation_analytics,
    get_company_analytics,
    get_job_and_ai_analytics,
    get_modification_analytics,
    get_platform_overview,
    get_publishing_analytics,
    list_company_comparison,
)
from app.core.config import get_settings
from app.models.analytics import ReportExecution, ScheduledReport
from app.services.audit_service import record_audit_event

REPORT_TYPES = {
    "COMPANY_PERFORMANCE",
    "JOB_GENERATION",
    "JOB_APPROVAL",
    "JOB_PUBLISHING",
    "INDEED_SYNC",
    "AI_QUALITY",
    "JOB_MODIFICATION",
    "REMOTE_ELIGIBILITY",
    "AUTOMATION_EXECUTION",
    "OPERATIONAL_FAILURE",
}


async def generate_report(
    db: AsyncSession,
    *,
    report_type: str,
    company_id: uuid.UUID | None,
    accessible_company_ids: list[uuid.UUID] | None,
    actor_user_id: uuid.UUID,
    filters: dict[str, Any] | None = None,
    scheduled_report_id: uuid.UUID | None = None,
) -> ReportExecution:
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unsupported report_type: {report_type}")

    settings = get_settings()
    scope_ids = [company_id] if company_id is not None else accessible_company_ids

    buf = io.StringIO()
    writer = csv.writer(buf)
    rows: list[list[Any]] = []

    if report_type == "COMPANY_PERFORMANCE":
        writer.writerow(
            [
                "company_id",
                "legal_name",
                "lifecycle_status",
                "total_jobs_generated",
                "confirmed_published_jobs",
                "approval_rate",
                "workflow_success_rate",
                "average_ai_quality_score",
            ]
        )
        if company_id is not None:
            comp = await get_company_analytics(db, company_id=company_id)
            m = comp["metrics"]
            rows.append(
                [
                    comp["company_id"],
                    comp["legal_name"],
                    comp["lifecycle_status"],
                    m["total_jobs_generated"],
                    m["confirmed_published_jobs"],
                    m["approval_rate"],
                    m["workflow_success_rate"],
                    m["average_ai_quality_score"],
                ]
            )
        else:
            for item in await list_company_comparison(
                db, company_ids=scope_ids, limit=min(500, settings.REPORT_MAX_EXPORT_ROWS)
            ):
                rows.append(
                    [
                        item["company_id"],
                        item["legal_name"],
                        item["lifecycle_status"],
                        item["total_jobs_generated"],
                        item["confirmed_published_jobs"],
                        item["approval_rate"],
                        item["workflow_success_rate"],
                        item["average_ai_quality_score"],
                    ]
                )
    elif report_type in {"JOB_PUBLISHING", "INDEED_SYNC"}:
        pub = await get_publishing_analytics(db, company_ids=scope_ids)
        writer.writerow(["metric", "value"])
        for k, v in pub.items():
            if not isinstance(v, dict):
                rows.append([k, v])
    elif report_type in {"JOB_GENERATION", "AI_QUALITY"}:
        ai = await get_job_and_ai_analytics(db, company_ids=scope_ids)
        writer.writerow(["metric", "value"])
        for k, v in ai.items():
            if not isinstance(v, (dict, list)):
                rows.append([k, v])
    elif report_type in {"JOB_MODIFICATION", "REMOTE_ELIGIBILITY"}:
        mod = await get_modification_analytics(db, company_ids=scope_ids)
        writer.writerow(["metric", "value"])
        for k, v in mod.items():
            if not isinstance(v, dict):
                rows.append([k, v])
    elif report_type == "AUTOMATION_EXECUTION":
        auto = await get_automation_analytics(db, company_ids=scope_ids)
        writer.writerow(["metric", "value"])
        for k, v in auto.items():
            if not isinstance(v, dict):
                rows.append([k, v])
    else:
        ov = await get_platform_overview(db, company_ids=scope_ids)
        writer.writerow(["metric", "value"])
        for k, v in ov.items():
            rows.append([k, v])

    for r in rows[: settings.REPORT_MAX_EXPORT_ROWS]:
        writer.writerow(r)

    report = ReportExecution(
        scheduled_report_id=scheduled_report_id,
        report_type=report_type,
        output_format="CSV",
        company_id=company_id,
        filters=filters or {},
        status="COMPLETED",
        row_count=len(rows),
        content_csv=buf.getvalue(),
        generated_by=actor_user_id,
        expires_at=datetime.now(UTC) + timedelta(days=settings.REPORT_RETENTION_DAYS),
    )
    db.add(report)
    await record_audit_event(
        db,
        action="analytics.report.generated",
        resource_type="report_execution",
        actor_user_id=actor_user_id,
        resource_id=str(report.id),
        metadata={
            "report_type": report_type,
            "company_id": str(company_id) if company_id else None,
            "row_count": len(rows),
        },
    )
    await db.commit()
    await db.refresh(report)
    return report


async def process_due_scheduled_reports(db: AsyncSession) -> list[str]:
    """Generate due ACTIVE scheduled reports without sending external emails automatically."""
    now = datetime.now(UTC)
    due = (
        await db.execute(
            select(ScheduledReport).where(
                ScheduledReport.status == "ACTIVE",
                ScheduledReport.next_execution_at.is_not(None),
                ScheduledReport.next_execution_at <= now,
            )
        )
    ).scalars().all()

    generated_ids: list[str] = []
    for sched in due:
        if sched.created_by is None:
            continue
        rep = await generate_report(
            db,
            report_type=sched.report_type,
            company_id=sched.company_id,
            accessible_company_ids=[sched.company_id] if sched.company_id else None,
            actor_user_id=sched.created_by,
            filters=sched.filters,
            scheduled_report_id=sched.id,
        )
        sched.last_executed_at = now
        days = 1 if sched.frequency == "DAILY" else (30 if sched.frequency == "MONTHLY" else 7)
        sched.next_execution_at = now + timedelta(days=days)
        await db.commit()
        generated_ids.append(str(rep.id))
    return generated_ids
