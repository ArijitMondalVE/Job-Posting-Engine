"""FastAPI router for Phase 11 Analytics, System Monitoring, Alerts & Reports."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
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
from app.analytics.alerts.alert_service import (
    evaluate_operational_alerts,
    transition_alert_status,
)
from app.analytics.monitoring.system_health_service import evaluate_system_health
from app.analytics.reports.report_service import generate_report
from app.api.deps import (
    enforce_company_scope,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.database.session import get_db
from app.models.analytics import ReportExecution, ScheduledReport, SystemAlert
from app.models.user import User
from app.schemas.analytics import (
    AlertActionRequest,
    CreateScheduledReportRequest,
    GenerateReportRequest,
    ReportExecutionOut,
    ScheduledReportOut,
    SystemAlertOut,
    UpdateScheduledReportRequest,
)
from app.services.audit_service import record_audit_event
from app.services.auth_service import extract_user_rbac
from app.workers.celery_app import TASK_QUEUES

router = APIRouter(tags=["analytics-monitoring"])


def _resolve_company_scope(
    user: User, company_id: uuid.UUID | None
) -> list[uuid.UUID] | None:
    roles, _, accessible_ids = extract_user_rbac(user)
    is_global = user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    )
    if company_id is not None:
        enforce_company_scope(user, company_id)
        return [company_id]
    return None if is_global else accessible_ids


# --- Platform & Domain Analytics ---


@router.get("/analytics/overview")
async def analytics_overview_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_platform_overview(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/companies")
async def analytics_companies_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.company.read"))
    ],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict]:
    scope_ids = _resolve_company_scope(current_user, None)
    return await list_company_comparison(
        db, company_ids=scope_ids, limit=limit, offset=offset
    )


@router.get("/analytics/jobs")
async def analytics_jobs_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.jobs.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_job_and_ai_analytics(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/publishing")
async def analytics_publishing_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.publishing.read"))
    ],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_publishing_analytics(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/ai")
async def analytics_ai_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.ai.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_job_and_ai_analytics(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/modifications")
async def analytics_modifications_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.jobs.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_modification_analytics(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


@router.get("/analytics/automation")
async def analytics_automation_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.automation.read"))
    ],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    scope_ids = _resolve_company_scope(current_user, company_id)
    return await get_automation_analytics(
        db, company_ids=scope_ids, date_from=date_from, date_to=date_to
    )


# --- Company Scoped Analytics ---


@router.get("/analytics/companies/{company_id}")
async def analytics_company_detail_endpoint(
    company_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.company.read"))
    ],
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
) -> dict:
    enforce_company_scope(current_user, company_id)
    try:
        return await get_company_analytics(
            db, company_id=company_id, date_from=date_from, date_to=date_to
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/analytics/companies/{company_id}/jobs")
async def analytics_company_jobs_endpoint(
    company_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.jobs.read"))],
) -> dict:
    enforce_company_scope(current_user, company_id)
    return await get_job_and_ai_analytics(db, company_ids=[company_id])


@router.get("/analytics/companies/{company_id}/publishing")
async def analytics_company_publishing_endpoint(
    company_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.publishing.read"))
    ],
) -> dict:
    enforce_company_scope(current_user, company_id)
    return await get_publishing_analytics(db, company_ids=[company_id])


@router.get("/analytics/companies/{company_id}/automation")
async def analytics_company_automation_endpoint(
    company_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.automation.read"))
    ],
) -> dict:
    enforce_company_scope(current_user, company_id)
    return await get_automation_analytics(db, company_ids=[company_id])


# --- System Monitoring & Alerts ---


@router.get("/monitoring/overview")
async def monitoring_system_overview_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.system.read"))],
) -> dict:
    health = await evaluate_system_health(db)
    open_alerts = (
        await db.execute(select(SystemAlert).where(SystemAlert.status == "OPEN"))
    ).scalars().all()
    return {"health": health, "open_alerts_count": len(open_alerts)}


@router.get("/monitoring/health")
async def monitoring_system_health_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.system.read"))],
) -> dict:
    return await evaluate_system_health(db)


@router.get("/monitoring/workers")
async def monitoring_workers_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.system.read"))],
) -> dict:
    health = await evaluate_system_health(db)
    return {
        "redis_status": health["redis"]["status"],
        "expired_worker_leases": health["queues"]["expired_worker_leases"],
        "queues_configured": [q.name for q in TASK_QUEUES],
    }


@router.get("/monitoring/queues")
async def monitoring_queues_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.system.read"))],
) -> dict:
    health = await evaluate_system_health(db)
    return {
        "queues": [q.name for q in TASK_QUEUES],
        "pending_outbox_events": health["queues"]["pending_outbox_events"],
        "queue_status": health["queues"]["status"],
    }


@router.get("/monitoring/dependencies")
async def monitoring_dependencies_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.system.read"))],
) -> dict:
    health = await evaluate_system_health(db)
    return {"database": health["database"], "redis": health["redis"]}


@router.get("/monitoring/alerts", response_model=list[SystemAlertOut])
async def list_alerts_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.alerts.read"))],
    alert_status: Annotated[str | None, Query(alias="status")] = None,
    severity: Annotated[str | None, Query()] = None,
    evaluate: Annotated[bool, Query()] = False,
) -> list[SystemAlertOut]:
    if evaluate:
        await evaluate_operational_alerts(db)
    stmt = select(SystemAlert).order_by(SystemAlert.last_occurred_at.desc())
    if alert_status:
        stmt = stmt.where(SystemAlert.status == alert_status)
    if severity:
        stmt = stmt.where(SystemAlert.severity == severity)
    items = (await db.execute(stmt)).scalars().all()
    return [SystemAlertOut.model_validate(i) for i in items]


@router.get("/monitoring/alerts/{alert_id}", response_model=SystemAlertOut)
async def get_alert_endpoint(
    alert_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.alerts.read"))],
) -> SystemAlertOut:
    alert = (
        await db.execute(select(SystemAlert).where(SystemAlert.id == alert_id))
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return SystemAlertOut.model_validate(alert)


@router.post("/monitoring/alerts/{alert_id}/acknowledge", response_model=SystemAlertOut)
async def acknowledge_alert_endpoint(
    alert_id: uuid.UUID,
    payload: AlertActionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.alerts.manage"))],
) -> SystemAlertOut:
    verify_csrf_if_cookie_auth(request)
    alert = (
        await db.execute(select(SystemAlert).where(SystemAlert.id == alert_id))
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    updated = await transition_alert_status(
        db,
        alert=alert,
        target_status="ACKNOWLEDGED",
        actor_user_id=current_user.id,
        comment=payload.comment,
    )
    return SystemAlertOut.model_validate(updated)


@router.post("/monitoring/alerts/{alert_id}/resolve", response_model=SystemAlertOut)
async def resolve_alert_endpoint(
    alert_id: uuid.UUID,
    payload: AlertActionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.alerts.manage"))],
) -> SystemAlertOut:
    verify_csrf_if_cookie_auth(request)
    alert = (
        await db.execute(select(SystemAlert).where(SystemAlert.id == alert_id))
    ).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    updated = await transition_alert_status(
        db,
        alert=alert,
        target_status="RESOLVED",
        actor_user_id=current_user.id,
        comment=payload.comment,
    )
    return SystemAlertOut.model_validate(updated)


# --- Reports & Scheduled Reports ---


@router.get("/reports", response_model=list[ReportExecutionOut])
async def list_reports_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.reports.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[ReportExecutionOut]:
    scope_ids = _resolve_company_scope(current_user, company_id)
    stmt = select(ReportExecution).order_by(ReportExecution.created_at.desc())
    if scope_ids is not None:
        stmt = stmt.where(ReportExecution.company_id.in_(scope_ids))
    items = (await db.execute(stmt)).scalars().all()
    return [ReportExecutionOut.model_validate(i) for i in items]


@router.post(
    "/reports/generate",
    response_model=ReportExecutionOut,
    status_code=status.HTTP_201_CREATED,
)
async def generate_report_endpoint(
    payload: GenerateReportRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.create"))
    ],
) -> ReportExecutionOut:
    verify_csrf_if_cookie_auth(request)
    scope_ids = _resolve_company_scope(current_user, payload.company_id)
    try:
        report = await generate_report(
            db,
            report_type=payload.report_type,
            company_id=payload.company_id,
            accessible_company_ids=scope_ids,
            actor_user_id=current_user.id,
            filters=payload.filters,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return ReportExecutionOut.model_validate(report)


@router.get("/reports/{report_id}", response_model=ReportExecutionOut)
async def get_report_endpoint(
    report_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("analytics.reports.read"))],
) -> ReportExecutionOut:
    rep = (
        await db.execute(select(ReportExecution).where(ReportExecution.id == report_id))
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if rep.company_id is not None:
        enforce_company_scope(current_user, rep.company_id)
    return ReportExecutionOut.model_validate(rep)


@router.get("/reports/{report_id}/download")
async def download_report_endpoint(
    report_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.export"))
    ],
) -> Response:
    rep = (
        await db.execute(select(ReportExecution).where(ReportExecution.id == report_id))
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if rep.company_id is not None:
        enforce_company_scope(current_user, rep.company_id)
    else:
        roles, _, _ = extract_user_rbac(current_user)
        if not (
            current_user.is_superuser
            or any(r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER"))
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-company report download denied",
            )

    await record_audit_event(
        db,
        action="analytics.report.downloaded",
        resource_type="report_execution",
        actor_user_id=current_user.id,
        resource_id=str(rep.id),
        metadata={"report_type": rep.report_type},
    )
    await db.commit()
    return Response(
        content=rep.content_csv or "",
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="report-{rep.report_type.lower()}.csv"'
        },
    )


@router.post(
    "/reports/schedules",
    response_model=ScheduledReportOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_scheduled_report_endpoint(
    payload: CreateScheduledReportRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.schedule"))
    ],
) -> ScheduledReportOut:
    verify_csrf_if_cookie_auth(request)
    if payload.company_id is not None:
        enforce_company_scope(current_user, payload.company_id)
    sched = ScheduledReport(
        name=payload.name,
        report_type=payload.report_type,
        output_format="CSV",
        frequency=payload.frequency,
        timezone=payload.timezone,
        company_id=payload.company_id,
        filters=payload.filters,
        recipient_user_ids=payload.recipient_user_ids,
        status="ACTIVE",
        next_execution_at=datetime.now(UTC) + timedelta(days=1),
        created_by=current_user.id,
    )
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    return ScheduledReportOut.model_validate(sched)


@router.get("/reports/schedules", response_model=list[ScheduledReportOut])
async def list_scheduled_reports_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("analytics.reports.read"))],
) -> list[ScheduledReportOut]:
    items = (
        await db.execute(
            select(ScheduledReport).order_by(ScheduledReport.created_at.desc())
        )
    ).scalars().all()
    return [ScheduledReportOut.model_validate(i) for i in items]


@router.put("/reports/schedules/{schedule_id}", response_model=ScheduledReportOut)
async def update_scheduled_report_endpoint(
    schedule_id: uuid.UUID,
    payload: UpdateScheduledReportRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.schedule"))
    ],
) -> ScheduledReportOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(ScheduledReport).where(ScheduledReport.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    if sched.company_id is not None:
        enforce_company_scope(current_user, sched.company_id)
    if payload.name is not None:
        sched.name = payload.name
    if payload.frequency is not None:
        sched.frequency = payload.frequency
    if payload.timezone is not None:
        sched.timezone = payload.timezone
    if payload.filters is not None:
        sched.filters = payload.filters
    await db.commit()
    await db.refresh(sched)
    return ScheduledReportOut.model_validate(sched)


@router.post("/reports/schedules/{schedule_id}/pause", response_model=ScheduledReportOut)
async def pause_scheduled_report_endpoint(
    schedule_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.schedule"))
    ],
) -> ScheduledReportOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(ScheduledReport).where(ScheduledReport.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    if sched.company_id is not None:
        enforce_company_scope(current_user, sched.company_id)
    sched.status = "PAUSED"
    await db.commit()
    await db.refresh(sched)
    return ScheduledReportOut.model_validate(sched)


@router.post("/reports/schedules/{schedule_id}/resume", response_model=ScheduledReportOut)
async def resume_scheduled_report_endpoint(
    schedule_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("analytics.reports.schedule"))
    ],
) -> ScheduledReportOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(ScheduledReport).where(ScheduledReport.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    if sched.company_id is not None:
        enforce_company_scope(current_user, sched.company_id)
    sched.status = "ACTIVE"
    await db.commit()
    await db.refresh(sched)
    return ScheduledReportOut.model_validate(sched)
