import csv
import io
import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import enforce_company_scope, require_permissions
from app.core.config import Settings, get_settings
from app.database.session import AsyncSessionLocal, get_db
from app.integrations.registries.base import NormalizedCompanyData, RegistryProviderError
from app.integrations.registries.registry_factory import (
    get_registry_adapter,
    seed_registry_sources,
)
from app.models.company import Company, CompanyRegistryRecord, DiscoveryJob, RegistrySource
from app.models.user import User
from app.schemas.company import (
    CompanyDetailResponse,
    CompanyIdentifierResponse,
    CompanyListResponse,
    CompanyOverviewResponse,
    CompanyProvenanceResponse,
    CompanySummaryResponse,
    CountryCount,
    DiscoverCompaniesRequest,
    DiscoveryJobResponse,
    RegistrySourceResponse,
)
from app.services.auth_service import extract_user_rbac
from app.services.cache_service import cache_service
from app.services.company_discovery_service import company_discovery_service
from app.workers.company_tasks import discover_companies_task

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/companies", tags=["Companies"])

_GLOBAL_COMPANY_ROLES = {"SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER"}


def _has_global_company_scope(user: User) -> bool:
    roles, _, _ = extract_user_rbac(user)
    return user.is_superuser or any(r in _GLOBAL_COMPANY_ROLES for r in roles)


def _to_company_summary(company: Company) -> CompanySummaryResponse:
    return CompanySummaryResponse(
        id=company.id,
        legal_name=company.legal_name,
        trading_name=company.trading_name,
        registration_number=company.registration_number,
        country_code=company.country_code,
        company_status=company.company_status,
        company_type=company.company_type,
        incorporation_date=company.incorporation_date,
        source_code=company.source.code if company.source else "",
        source_name=company.source.name if company.source else "",
        lifecycle_status=company.lifecycle_status,
        last_checked_at=company.last_checked_at,
        created_at=company.created_at,
    )


def _to_discovery_job_response(job: DiscoveryJob) -> DiscoveryJobResponse:
    return DiscoveryJobResponse(
        id=job.id,
        requested_by_user_id=job.requested_by_user_id,
        registry_source_id=job.registry_source_id,
        registry_source_code=job.source.code if job.source else "",
        search_query=job.search_query,
        country_code=job.country_code,
        status=job.status,
        total_results=job.total_results,
        imported_count=job.imported_count,
        updated_count=job.updated_count,
        skipped_count=job.skipped_count,
        failed_count=job.failed_count,
        error_summary=job.error_summary,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


async def _run_discovery_fallback(job_id: uuid.UUID, page: int, page_size: int) -> None:
    """Fallback execution when Celery broker is unavailable in local dev."""
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(DiscoveryJob).where(DiscoveryJob.id == job_id))
        ).scalar_one_or_none()
        if job is None:
            return
        source = (
            await db.execute(
                select(RegistrySource).where(RegistrySource.id == job.registry_source_id)
            )
        ).scalar_one()
        adapter = get_registry_adapter(source.code, settings)
        await company_discovery_service.execute_discovery_job(
            db, job=job, source=source, adapter=adapter, page=page, page_size=page_size
        )


@router.get(
    "/registry-sources",
    response_model=list[RegistrySourceResponse],
    summary="List active configured commercial register sources",
)
async def list_registry_sources(
    _current_user: Annotated[User, Depends(require_permissions("registry_sources.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[RegistrySourceResponse]:
    cache_key = cache_service.registry_sources_key()
    cached = await cache_service.get_json(cache_key)
    if cached is not None:
        return [RegistrySourceResponse.model_validate(item) for item in cached]

    await seed_registry_sources(db, settings)
    rows = (
        await db.execute(
            select(RegistrySource)
            .where(RegistrySource.is_active.is_(True))
            .order_by(RegistrySource.country_code, RegistrySource.name)
        )
    ).scalars().all()
    result = [
        RegistrySourceResponse(
            id=r.id,
            code=r.code,
            name=r.name,
            country_code=r.country_code,
            source_type=r.source_type,
            base_url=r.base_url,
            documentation_url=r.documentation_url,
            is_active=r.is_active,
            requires_api_key=r.requires_api_key,
        )
        for r in rows
    ]
    await cache_service.set_json(
        cache_key,
        [item.model_dump(mode="json") for item in result],
        ttl_seconds=cache_service.REGISTRY_SOURCES_TTL,
    )
    return result


@router.get(
    "/overview",
    response_model=CompanyOverviewResponse,
    summary="Get company intelligence overview metrics",
)
async def get_company_overview(
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompanyOverviewResponse:
    base_query = select(Company)
    if not _has_global_company_scope(current_user):
        _, _, company_ids = extract_user_rbac(current_user)
        base_query = base_query.where(Company.id.in_(company_ids))

    companies = (await db.execute(base_query)).scalars().all()
    total = len(companies)
    active = sum(1 for c in companies if c.company_status == "active")
    inactive = total - active

    country_map: dict[str, int] = {}
    lifecycle_map: dict[str, int] = {}
    for c in companies:
        country_map[c.country_code] = country_map.get(c.country_code, 0) + 1
        lifecycle_map[c.lifecycle_status] = lifecycle_map.get(c.lifecycle_status, 0) + 1
    by_country = [
        CountryCount(country_code=code, count=count)
        for code, count in sorted(country_map.items())
    ]

    jobs_query = select(DiscoveryJob).order_by(DiscoveryJob.created_at.desc())
    if not _has_global_company_scope(current_user):
        jobs_query = jobs_query.where(DiscoveryJob.requested_by_user_id == current_user.id)
    all_jobs = (await db.execute(jobs_query.limit(20))).scalars().all()
    running = sum(1 for j in all_jobs if j.status in {"PENDING", "RUNNING"})

    return CompanyOverviewResponse(
        total_companies=total,
        active_companies=active,
        inactive_companies=inactive,
        by_country=by_country,
        lifecycle_counts=lifecycle_map,
        running_discovery_jobs=running,
        recent_discoveries=[_to_discovery_job_response(j) for j in all_jobs[:5]],
    )


@router.get(
    "/discovery-jobs",
    response_model=list[DiscoveryJobResponse],
    summary="List company discovery jobs visible to the user",
)
async def list_discovery_jobs(
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[DiscoveryJobResponse]:
    stmt = select(DiscoveryJob).order_by(DiscoveryJob.created_at.desc()).limit(limit)
    if not _has_global_company_scope(current_user):
        stmt = stmt.where(DiscoveryJob.requested_by_user_id == current_user.id)
    jobs = (await db.execute(stmt)).scalars().all()
    return [_to_discovery_job_response(j) for j in jobs]


@router.get(
    "/discovery-jobs/{job_id}",
    response_model=DiscoveryJobResponse,
    summary="Get discovery job status and statistics",
)
async def get_discovery_job(
    job_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DiscoveryJobResponse:
    job = (
        await db.execute(select(DiscoveryJob).where(DiscoveryJob.id == job_id))
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Discovery job not found")
    if not _has_global_company_scope(current_user) and job.requested_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return _to_discovery_job_response(job)


@router.post(
    "/discover",
    response_model=DiscoveryJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a background company discovery job",
)
async def discover_companies(
    payload: DiscoverCompaniesRequest,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(require_permissions("companies.discover"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DiscoveryJobResponse:
    await seed_registry_sources(db, settings)
    source = (
        await db.execute(
            select(RegistrySource).where(
                RegistrySource.code == payload.registry_source.strip().lower(),
                RegistrySource.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Registry source '{payload.registry_source}' not found or inactive",
        )
    if source.country_code != payload.country_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Registry source '{source.code}' serves country '{source.country_code}', not '{payload.country_code}'",
        )

    job = DiscoveryJob(
        requested_by_user_id=current_user.id,
        registry_source_id=source.id,
        search_query=payload.search_query.strip(),
        country_code=payload.country_code,
        status="PENDING",
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    try:
        discover_companies_task.delay(str(job.id), payload.page, payload.page_size)
    except Exception as exc:  # noqa: BLE001
        logger.info("Celery broker unavailable (%s); running discovery via BackgroundTasks", exc)
        background_tasks.add_task(_run_discovery_fallback, job.id, payload.page, payload.page_size)

    return _to_discovery_job_response(job)


@router.post(
    "/search",
    response_model=list[NormalizedCompanyData],
    summary="Synchronous preview search against a commercial register",
)
async def preview_search_companies(
    payload: DiscoverCompaniesRequest,
    _current_user: Annotated[User, Depends(require_permissions("companies.discover"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[NormalizedCompanyData]:
    try:
        adapter = get_registry_adapter(payload.registry_source, settings)
        result = await adapter.search_companies(
            payload.search_query,
            country_code=payload.country_code,
            page=payload.page,
            page_size=payload.page_size,
        )
        return result.items
    except RegistryProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/export",
    summary="Export authorized discovered companies as CSV",
)
async def export_companies_csv(
    current_user: Annotated[User, Depends(require_permissions("companies.export"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    stmt = select(Company).order_by(Company.legal_name.asc())
    if not _has_global_company_scope(current_user):
        _, _, company_ids = extract_user_rbac(current_user)
        stmt = stmt.where(Company.id.in_(company_ids))
    companies = (await db.execute(stmt)).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "legal_name",
            "registration_number",
            "country_code",
            "company_status",
            "company_type",
            "incorporation_date",
            "registered_address",
            "source_code",
            "source_reference",
            "last_checked_at",
        ]
    )
    for c in companies:
        writer.writerow(
            [
                str(c.id),
                c.legal_name,
                c.registration_number,
                c.country_code,
                c.company_status,
                c.company_type or "",
                c.incorporation_date.isoformat() if c.incorporation_date else "",
                c.registered_address or "",
                c.source.code if c.source else "",
                c.source_reference,
                c.last_checked_at.isoformat() if c.last_checked_at else "",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="companies_export.csv"'},
    )


@router.get(
    "",
    response_model=CompanyListResponse,
    summary="List stored discovered companies with filters and pagination",
)
async def list_companies(
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    search: Annotated[str | None, Query()] = None,
    country_code: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    registry_source: Annotated[str | None, Query()] = None,
    company_status: Annotated[str | None, Query()] = None,
    lifecycle_status: Annotated[str | None, Query()] = None,
    sort_by: Annotated[str, Query()] = "created_at",
    sort_order: Annotated[str, Query()] = "desc",
) -> CompanyListResponse:
    stmt = select(Company)
    count_stmt = select(func.count()).select_from(Company)

    if not _has_global_company_scope(current_user):
        _, _, company_ids = extract_user_rbac(current_user)
        stmt = stmt.where(Company.id.in_(company_ids))
        count_stmt = count_stmt.where(Company.id.in_(company_ids))

    if search:
        term = f"%{search.strip()}%"
        cond = or_(Company.legal_name.ilike(term), Company.registration_number.ilike(term))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if country_code:
        cc = country_code.strip().upper()
        stmt = stmt.where(Company.country_code == cc)
        count_stmt = count_stmt.where(Company.country_code == cc)
    if company_status:
        st = company_status.strip().lower()
        stmt = stmt.where(Company.company_status == st)
        count_stmt = count_stmt.where(Company.company_status == st)
    if lifecycle_status:
        ls = lifecycle_status.strip().upper()
        stmt = stmt.where(Company.lifecycle_status == ls)
        count_stmt = count_stmt.where(Company.lifecycle_status == ls)
    if registry_source:
        src = (
            await db.execute(
                select(RegistrySource).where(
                    RegistrySource.code == registry_source.strip().lower()
                )
            )
        ).scalar_one_or_none()
        if src is None:
            return CompanyListResponse(items=[], total=0, page=page, page_size=page_size)
        stmt = stmt.where(Company.source_id == src.id)
        count_stmt = count_stmt.where(Company.source_id == src.id)

    sort_col = {
        "legal_name": Company.legal_name,
        "registration_number": Company.registration_number,
        "last_checked_at": Company.last_checked_at,
        "created_at": Company.created_at,
    }.get(sort_by, Company.created_at)
    order_fn = asc if sort_order.lower() == "asc" else desc

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = (
        await db.execute(
            stmt.order_by(order_fn(sort_col)).offset((page - 1) * page_size).limit(page_size)
        )
    ).scalars().all()

    return CompanyListResponse(
        items=[_to_company_summary(c) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{company_id}",
    response_model=CompanyDetailResponse,
    summary="Get normalized company details and provenance",
)
async def get_company_detail(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompanyDetailResponse:
    enforce_company_scope(current_user, company_id)

    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    records = (
        await db.execute(
            select(CompanyRegistryRecord)
            .where(CompanyRegistryRecord.company_id == company.id)
            .order_by(CompanyRegistryRecord.retrieved_at.desc())
            .limit(5)
        )
    ).scalars().all()

    return CompanyDetailResponse(
        **_to_company_summary(company).model_dump(),
        registered_address=company.registered_address,
        postal_code=company.postal_code,
        city=company.city,
        region=company.region,
        country=company.country,
        dissolution_date=company.dissolution_date,
        industry_code=company.industry_code,
        industry_description=company.industry_description,
        website=company.website,
        source_reference=company.source_reference,
        registry_last_updated_at=company.registry_last_updated_at,
        identifiers=[
            CompanyIdentifierResponse(
                id=i.id,
                identifier_type=i.identifier_type,
                identifier_value=i.identifier_value,
                country_code=i.country_code,
            )
            for i in company.identifiers
        ],
        provenance_records=[
            CompanyProvenanceResponse(
                id=r.id,
                source_reference=r.source_reference,
                retrieved_at=r.retrieved_at,
                source_updated_at=r.source_updated_at,
                source_payload_hash=r.source_payload_hash,
            )
            for r in records
        ],
    )


@router.post(
    "/{company_id}/refresh",
    response_model=CompanyDetailResponse,
    summary="Refresh a company from its commercial register source",
)
async def refresh_company(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.refresh"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CompanyDetailResponse:
    enforce_company_scope(current_user, company_id)

    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    try:
        await company_discovery_service.refresh_company(
            db, company=company, settings=settings
        )
    except RegistryProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return await get_company_detail(company_id, current_user, db)
