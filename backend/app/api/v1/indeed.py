import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_company_scope,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.company import Company
from app.models.indeed import (
    IndeedCareerSiteReadiness,
    IndeedClientIntegration,
    IndeedCommercialSubscription,
    IndeedEligibilityEvaluation,
    IndeedEmployerMapping,
    IndeedSyncCheckpoint,
    IndeedSyncEvent,
)
from app.models.user import User
from app.schemas.indeed import (
    CareerSiteReadinessResponse,
    CareerSiteUpdateRequest,
    ClientIntegrationResponse,
    EligibilityEvaluationResponse,
    EmployerMappingCreateRequest,
    EmployerMappingResponse,
    OptOutRequest,
    PartnerConfigResponse,
    SubscriptionResponse,
    SubscriptionUpdateRequest,
    SyncCheckpointResponse,
    SyncEventResponse,
)
from app.services.indeed_service import indeed_service

router = APIRouter(tags=["Indeed Partner Integration"])


async def _get_scoped_company(
    company_id: uuid.UUID, user: User, db: AsyncSession
) -> Company:
    enforce_company_scope(user, company_id)
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


# --- Global Partner Endpoints ---


@router.get("/indeed/integration", response_model=PartnerConfigResponse)
async def get_partner_integration(
    _user: Annotated[User, Depends(require_permissions("indeed.integration.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PartnerConfigResponse:
    cfg = await indeed_service.get_or_create_partner_config(db, settings)
    return PartnerConfigResponse.model_validate(cfg, from_attributes=True)


@router.get("/indeed/integration/status")
async def get_partner_status(
    _user: Annotated[User, Depends(require_permissions("indeed.integration.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    cfg = await indeed_service.get_or_create_partner_config(db, settings)
    return {
        "environment": cfg.environment,
        "partner_status": cfg.partner_status,
        "job_sync_service_status": cfg.job_sync_service_status,
        "indeed_apply_status": cfg.indeed_apply_status,
        "production_publishing_enabled": False,
        "credentials_configured": bool(settings.INDEED_CLIENT_ID and settings.INDEED_CLIENT_SECRET),
    }


@router.post(
    "/indeed/integration/health-check",
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def partner_health_check(
    current_user: Annotated[User, Depends(require_permissions("indeed.integration.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    return await indeed_service.run_partner_health_check(
        db, settings=settings, actor_user_id=current_user.id
    )


@router.get("/indeed/integration/capabilities")
async def get_partner_capabilities(
    _user: Annotated[User, Depends(require_permissions("indeed.integration.read"))],
) -> dict[str, object]:
    return {
        "phase": "PHASE_6_FOUNDATION",
        "production_publishing_enabled": False,
        "apis": {
            "job_sync_api": "Contract & mock/sandbox client implemented; production mutations disabled",
            "employer_data_api": "Deferred pending Indeed partner provisioning",
            "indeed_apply": "Tracked separately; not provisioned in Phase 6",
            "job_update_api": "Not substituted for Job Sync ATS integration",
        },
    }


# --- Per-Company Employer Mappings ---


@router.get("/companies/{company_id}/indeed/employer", response_model=EmployerMappingResponse | None)
async def get_employer_mapping(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.employers.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmployerMappingResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    row = (
        await db.execute(
            select(IndeedEmployerMapping)
            .where(IndeedEmployerMapping.company_id == company_id)
            .order_by(IndeedEmployerMapping.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return EmployerMappingResponse.model_validate(row, from_attributes=True) if row else None


@router.post(
    "/companies/{company_id}/indeed/employer/mapping",
    response_model=EmployerMappingResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_employer_mapping(
    company_id: uuid.UUID,
    payload: EmployerMappingCreateRequest,
    current_user: Annotated[User, Depends(require_permissions("indeed.employers.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmployerMappingResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    mapping = await indeed_service.create_or_update_employer_mapping(
        db,
        company=company,
        indeed_employer_id=payload.indeed_employer_id,
        employer_display_name=payload.employer_display_name,
        employer_type=payload.employer_type,
        mapping_source=payload.mapping_source,
        approve=payload.approve,
        actor_user_id=current_user.id,
    )
    return EmployerMappingResponse.model_validate(mapping, from_attributes=True)


@router.get(
    "/companies/{company_id}/indeed/employer/history",
    response_model=list[EmployerMappingResponse],
)
async def list_employer_mapping_history(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.employers.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[EmployerMappingResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(IndeedEmployerMapping)
            .where(IndeedEmployerMapping.company_id == company_id)
            .order_by(IndeedEmployerMapping.created_at.desc())
        )
    ).scalars().all()
    return [EmployerMappingResponse.model_validate(r, from_attributes=True) for r in rows]


# --- Subscription & Career-Site Readiness ---


@router.put(
    "/companies/{company_id}/indeed/subscription",
    response_model=SubscriptionResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def update_subscription(
    company_id: uuid.UUID,
    payload: SubscriptionUpdateRequest,
    current_user: Annotated[User, Depends(require_permissions("indeed.clients.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubscriptionResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    sub = await indeed_service.set_commercial_subscription(
        db,
        company=company,
        subscription_status=payload.subscription_status,
        source_system=payload.source_system,
        source_reference=payload.source_reference,
        actor_user_id=current_user.id,
    )
    return SubscriptionResponse.model_validate(sub, from_attributes=True)


@router.get("/companies/{company_id}/indeed/subscription", response_model=SubscriptionResponse | None)
async def get_subscription(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.eligibility.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SubscriptionResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    sub = (
        await db.execute(
            select(IndeedCommercialSubscription).where(
                IndeedCommercialSubscription.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    return SubscriptionResponse.model_validate(sub, from_attributes=True) if sub else None


@router.put(
    "/companies/{company_id}/indeed/career-site",
    response_model=CareerSiteReadinessResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def update_career_site(
    company_id: uuid.UUID,
    payload: CareerSiteUpdateRequest,
    current_user: Annotated[User, Depends(require_permissions("indeed.clients.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CareerSiteReadinessResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rec = await indeed_service.update_career_site_readiness(
        db,
        company=company,
        career_site_url=payload.career_site_url,
        domain_id=payload.domain_id,
        publicly_accessible=payload.publicly_accessible,
        is_job_source_of_truth=payload.is_job_source_of_truth,
        actor_user_id=current_user.id,
    )
    return CareerSiteReadinessResponse.model_validate(rec, from_attributes=True)


@router.get(
    "/companies/{company_id}/indeed/career-site",
    response_model=CareerSiteReadinessResponse | None,
)
async def get_career_site(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.eligibility.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CareerSiteReadinessResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    rec = (
        await db.execute(
            select(IndeedCareerSiteReadiness).where(
                IndeedCareerSiteReadiness.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    return CareerSiteReadinessResponse.model_validate(rec, from_attributes=True) if rec else None


# --- Eligibility ---


@router.post(
    "/companies/{company_id}/indeed/eligibility/evaluate",
    response_model=EligibilityEvaluationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def evaluate_company_eligibility(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.eligibility.evaluate"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EligibilityEvaluationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ev = await indeed_service.evaluate_eligibility(
        db, company=company, settings=settings, actor_user_id=current_user.id
    )
    return EligibilityEvaluationResponse.model_validate(ev, from_attributes=True)


@router.get(
    "/companies/{company_id}/indeed/eligibility",
    response_model=EligibilityEvaluationResponse | None,
)
async def get_latest_eligibility(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.eligibility.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EligibilityEvaluationResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    row = (
        await db.execute(
            select(IndeedEligibilityEvaluation)
            .where(IndeedEligibilityEvaluation.company_id == company_id)
            .order_by(IndeedEligibilityEvaluation.evaluated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return EligibilityEvaluationResponse.model_validate(row, from_attributes=True) if row else None


@router.get(
    "/companies/{company_id}/indeed/eligibility/history",
    response_model=list[EligibilityEvaluationResponse],
)
async def list_eligibility_history(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.eligibility.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[EligibilityEvaluationResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(IndeedEligibilityEvaluation)
            .where(IndeedEligibilityEvaluation.company_id == company_id)
            .order_by(IndeedEligibilityEvaluation.evaluated_at.desc())
        )
    ).scalars().all()
    return [EligibilityEvaluationResponse.model_validate(r, from_attributes=True) for r in rows]


# --- Client Integration & Opt-Out ---


@router.post(
    "/companies/{company_id}/indeed/integration/request",
    response_model=ClientIntegrationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def request_client_integration(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.integration.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ClientIntegrationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rec = await indeed_service.request_client_integration(
        db, company=company, settings=settings, actor_user_id=current_user.id
    )
    return ClientIntegrationResponse.model_validate(rec, from_attributes=True)


@router.get(
    "/companies/{company_id}/indeed/integration",
    response_model=ClientIntegrationResponse | None,
)
async def get_client_integration(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.integration.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClientIntegrationResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    rec = (
        await db.execute(
            select(IndeedClientIntegration).where(
                IndeedClientIntegration.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    return ClientIntegrationResponse.model_validate(rec, from_attributes=True) if rec else None


@router.post(
    "/companies/{company_id}/indeed/integration/opt-out",
    response_model=ClientIntegrationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def opt_out_client_integration(
    company_id: uuid.UUID,
    payload: OptOutRequest,
    current_user: Annotated[User, Depends(require_permissions("indeed.clients.opt_out"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClientIntegrationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rec = await indeed_service.opt_out_client(
        db, company=company, reason=payload.reason, actor_user_id=current_user.id
    )
    return ClientIntegrationResponse.model_validate(rec, from_attributes=True)


@router.post(
    "/companies/{company_id}/indeed/integration/disable",
    response_model=ClientIntegrationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def disable_client_integration(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.clients.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClientIntegrationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rec = await indeed_service.disable_client_integration(
        db, company=company, actor_user_id=current_user.id
    )
    return ClientIntegrationResponse.model_validate(rec, from_attributes=True)


# --- Synchronization Foundation ---


@router.get("/companies/{company_id}/indeed/sync/checkpoints", response_model=list[SyncCheckpointResponse])
async def list_sync_checkpoints(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.sync.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SyncCheckpointResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(IndeedSyncCheckpoint).where(IndeedSyncCheckpoint.company_id == company_id)
        )
    ).scalars().all()
    return [SyncCheckpointResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get("/companies/{company_id}/indeed/sync/events", response_model=list[SyncEventResponse])
async def list_sync_events(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.sync.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SyncEventResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(IndeedSyncEvent)
            .where(IndeedSyncEvent.company_id == company_id)
            .order_by(IndeedSyncEvent.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [SyncEventResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/companies/{company_id}/indeed/sync/reconcile",
    response_model=SyncEventResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def reconcile_company_sync(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("indeed.sync.reconcile"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SyncEventResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ev = await indeed_service.reconcile_company_sync(
        db, company=company, actor_user_id=current_user.id
    )
    return SyncEventResponse.model_validate(ev, from_attributes=True)
