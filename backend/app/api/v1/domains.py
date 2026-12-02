import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_company_scope,
    require_authenticated_user,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.integrations.domains.registry import (
    list_available_domain_providers,
    list_available_email_providers,
)
from app.integrations.domains.schemas import ProviderMetadata
from app.integrations.domains.secrets import secrets_manager
from app.models.company import Company
from app.models.domain import (
    DNSChangePlan,
    DNSRecord,
    Domain,
    DomainOwnershipVerification,
    DomainProviderConnection,
    EmailDomainConfiguration,
)
from app.models.user import User
from app.schemas.domain import (
    DisconnectRequest,
    DNSChangePlanApproveRequest,
    DNSChangePlanCreateRequest,
    DNSChangePlanResponse,
    DNSRecordResponse,
    DNSSyncResponse,
    DomainCreateRequest,
    DomainResponse,
    EmailConfigCreateRequest,
    EmailConfigCreateResponse,
    EmailConfigResponse,
    OwnershipChallengeResponse,
    OwnershipCheckRequest,
    ProviderConnectionResponse,
    ProviderConnectRequest,
)
from app.services.dns_service import dns_service
from app.services.domain_service import domain_service
from app.services.email_config_service import email_config_service

router = APIRouter(tags=["Domains & Infrastructure"])


async def _get_scoped_company_and_domain(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> tuple[Company, Domain]:
    enforce_company_scope(user, company_id)
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    domain = (
        await db.execute(
            select(Domain).where(Domain.id == domain_id, Domain.company_id == company_id)
        )
    ).scalar_one_or_none()
    if domain is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found")
    return company, domain


def _meta(request: Request) -> tuple[str | None, str | None]:
    return (
        request.client.host if request.client else None,
        request.headers.get("user-agent"),
    )


@router.get("/domain-providers", response_model=list[ProviderMetadata])
async def get_domain_providers(
    _user: Annotated[User, Depends(require_authenticated_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[ProviderMetadata]:
    return list_available_domain_providers(settings)


@router.get("/email-providers", response_model=list[ProviderMetadata])
async def get_email_providers(
    _user: Annotated[User, Depends(require_authenticated_user)],
) -> list[ProviderMetadata]:
    return list_available_email_providers()


@router.post(
    "/companies/{company_id}/domains",
    response_model=DomainResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_domain(
    company_id: uuid.UUID,
    payload: DomainCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("domains.create"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DomainResponse:
    enforce_company_scope(current_user, company_id)
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    ip, ua = _meta(request)
    domain = await domain_service.add_domain(
        db,
        company=company,
        domain_name=payload.domain_name,
        registrar_name=payload.registrar_name,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return DomainResponse.model_validate(domain, from_attributes=True)


@router.get("/companies/{company_id}/domains", response_model=list[DomainResponse])
async def list_domains(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("domains.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DomainResponse]:
    enforce_company_scope(current_user, company_id)
    rows = (
        await db.execute(
            select(Domain).where(Domain.company_id == company_id).order_by(Domain.created_at.desc())
        )
    ).scalars().all()
    return [DomainResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get("/companies/{company_id}/domains/{domain_id}", response_model=DomainResponse)
async def get_domain(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("domains.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DomainResponse:
    _, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    return DomainResponse.model_validate(domain, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/disconnect",
    response_model=DomainResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def disconnect_domain(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    payload: DisconnectRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("domains.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DomainResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    ip, ua = _meta(request)
    updated = await domain_service.disconnect_domain(
        db,
        company=company,
        domain=domain,
        reason=payload.reason,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return DomainResponse.model_validate(updated, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/ownership-verification",
    response_model=OwnershipChallengeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def issue_ownership_challenge(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("domains.verify"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OwnershipChallengeResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    ip, ua = _meta(request)
    challenge = await domain_service.create_ownership_challenge(
        db,
        company=company,
        domain=domain,
        settings=settings,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return OwnershipChallengeResponse.model_validate(challenge, from_attributes=True)


@router.get(
    "/companies/{company_id}/domains/{domain_id}/ownership-verification",
    response_model=OwnershipChallengeResponse | None,
)
async def get_ownership_challenge(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("domains.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OwnershipChallengeResponse | None:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    row = (
        await db.execute(
            select(DomainOwnershipVerification)
            .where(DomainOwnershipVerification.domain_id == domain_id)
            .order_by(DomainOwnershipVerification.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return OwnershipChallengeResponse.model_validate(row, from_attributes=True) if row else None


@router.post(
    "/companies/{company_id}/domains/{domain_id}/ownership-verification/check",
    response_model=OwnershipChallengeResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def check_ownership_challenge(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("domains.verify"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: OwnershipCheckRequest | None = None,
) -> OwnershipChallengeResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    ip, ua = _meta(request)
    challenge = await domain_service.check_ownership_verification(
        db,
        company=company,
        domain=domain,
        actor_user_id=current_user.id,
        observed_txt_records=payload.observed_txt_records if payload else None,
        settings=settings,
        ip_address=ip,
        user_agent=ua,
    )
    return OwnershipChallengeResponse.model_validate(challenge, from_attributes=True)


@router.get(
    "/companies/{company_id}/domains/{domain_id}/provider-connections",
    response_model=list[ProviderConnectionResponse],
)
async def list_provider_connections(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("domains.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ProviderConnectionResponse]:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    rows = (
        await db.execute(
            select(DomainProviderConnection)
            .where(DomainProviderConnection.domain_id == domain_id)
            .order_by(DomainProviderConnection.created_at.desc())
        )
    ).scalars().all()
    return [ProviderConnectionResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/companies/{company_id}/domains/{domain_id}/provider-connections",
    response_model=ProviderConnectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def connect_provider(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    payload: ProviderConnectRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("domains.connect_provider"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProviderConnectionResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    ip, ua = _meta(request)
    conn = await domain_service.connect_provider(
        db,
        company=company,
        domain=domain,
        provider_type=payload.provider_type,
        provider_name=payload.provider_name,
        raw_api_token=payload.api_token,
        external_account_reference=payload.external_account_reference,
        settings=settings,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return ProviderConnectionResponse.model_validate(conn, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/provider-connections/{connection_id}/disconnect",
    response_model=ProviderConnectionResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def disconnect_provider_connection(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    connection_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("domains.disconnect_provider"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ProviderConnectionResponse:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    conn = (
        await db.execute(
            select(DomainProviderConnection).where(
                DomainProviderConnection.id == connection_id,
                DomainProviderConnection.domain_id == domain_id,
            )
        )
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    secrets_manager.revoke_secret(conn.credential_reference)
    conn.connection_status = "DISCONNECTED"
    conn.disconnected_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(conn)
    return ProviderConnectionResponse.model_validate(conn, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/sync",
    response_model=DNSSyncResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def sync_dns_records(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.records.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DNSSyncResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    records, warnings = await dns_service.sync_records(
        db,
        company=company,
        domain=domain,
        settings=settings,
        actor_user_id=current_user.id,
    )
    return DNSSyncResponse(
        records=[DNSRecordResponse.model_validate(r, from_attributes=True) for r in records],
        warnings=warnings,
    )


@router.get(
    "/companies/{company_id}/domains/{domain_id}/dns/records",
    response_model=list[DNSRecordResponse],
)
async def list_dns_records(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.records.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DNSRecordResponse]:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    rows = (
        await db.execute(
            select(DNSRecord)
            .where(DNSRecord.domain_id == domain_id)
            .order_by(DNSRecord.record_type, DNSRecord.record_name)
        )
    ).scalars().all()
    return [DNSRecordResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans",
    response_model=DNSChangePlanResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    payload: DNSChangePlanCreateRequest,
    current_user: Annotated[User, Depends(require_permissions("dns.change_plan.create"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DNSChangePlanResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = await dns_service.create_change_plan(
        db,
        company=company,
        domain=domain,
        purpose=payload.purpose,
        items_payload=[item.model_dump() for item in payload.items],
        idempotency_key=payload.idempotency_key,
        actor_user_id=current_user.id,
    )
    return DNSChangePlanResponse.model_validate(plan, from_attributes=True)


@router.get(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans",
    response_model=list[DNSChangePlanResponse],
)
async def list_dns_change_plans(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.records.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DNSChangePlanResponse]:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    rows = (
        await db.execute(
            select(DNSChangePlan)
            .where(DNSChangePlan.domain_id == domain_id)
            .order_by(DNSChangePlan.created_at.desc())
        )
    ).scalars().all()
    return [DNSChangePlanResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans/{plan_id}",
    response_model=DNSChangePlanResponse,
)
async def get_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    plan_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.records.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DNSChangePlanResponse:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = (
        await db.execute(
            select(DNSChangePlan).where(
                DNSChangePlan.id == plan_id, DNSChangePlan.domain_id == domain_id
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change plan not found")
    return DNSChangePlanResponse.model_validate(plan, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans/{plan_id}/approve",
    response_model=DNSChangePlanResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def approve_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    plan_id: uuid.UUID,
    payload: DNSChangePlanApproveRequest,
    current_user: Annotated[User, Depends(require_permissions("dns.change_plan.approve"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DNSChangePlanResponse:
    company, _ = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = (
        await db.execute(
            select(DNSChangePlan).where(
                DNSChangePlan.id == plan_id, DNSChangePlan.domain_id == domain_id
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change plan not found")
    updated = await dns_service.approve_change_plan(
        db,
        company=company,
        plan=plan,
        approver=current_user,
        confirm_destructive=payload.confirm_destructive,
    )
    return DNSChangePlanResponse.model_validate(updated, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans/{plan_id}/execute",
    response_model=DNSChangePlanResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def execute_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    plan_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.change_plan.execute"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DNSChangePlanResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = (
        await db.execute(
            select(DNSChangePlan).where(
                DNSChangePlan.id == plan_id, DNSChangePlan.domain_id == domain_id
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change plan not found")
    updated = await dns_service.execute_change_plan(
        db,
        company=company,
        domain=domain,
        plan=plan,
        settings=settings,
        actor_user_id=current_user.id,
    )
    return DNSChangePlanResponse.model_validate(updated, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans/{plan_id}/cancel",
    response_model=DNSChangePlanResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def cancel_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    plan_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.change_plan.create"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DNSChangePlanResponse:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = (
        await db.execute(
            select(DNSChangePlan).where(
                DNSChangePlan.id == plan_id, DNSChangePlan.domain_id == domain_id
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change plan not found")
    if plan.change_status not in {"DRAFT", "PENDING_APPROVAL", "APPROVED"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Plan cannot be cancelled")
    plan.change_status = "CANCELLED"
    await db.commit()
    await db.refresh(plan)
    return DNSChangePlanResponse.model_validate(plan, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/dns/change-plans/{plan_id}/rollback",
    response_model=DNSChangePlanResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def rollback_dns_change_plan(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    plan_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("dns.change_plan.rollback"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DNSChangePlanResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    plan = (
        await db.execute(
            select(DNSChangePlan).where(
                DNSChangePlan.id == plan_id, DNSChangePlan.domain_id == domain_id
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Change plan not found")
    updated = await dns_service.rollback_change_plan(
        db,
        company=company,
        domain=domain,
        plan=plan,
        settings=settings,
        actor_user_id=current_user.id,
    )
    return DNSChangePlanResponse.model_validate(updated, from_attributes=True)


@router.post(
    "/companies/{company_id}/domains/{domain_id}/email/configurations",
    response_model=EmailConfigCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_email_configuration(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    payload: EmailConfigCreateRequest,
    current_user: Annotated[User, Depends(require_permissions("email.configuration.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EmailConfigCreateResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    config, plan = await email_config_service.configure_email_domain(
        db,
        company=company,
        domain=domain,
        email_provider=payload.email_provider,
        actor_user_id=current_user.id,
    )
    return EmailConfigCreateResponse(
        configuration=EmailConfigResponse.model_validate(config, from_attributes=True),
        dns_change_plan=DNSChangePlanResponse.model_validate(plan, from_attributes=True),
    )


@router.get(
    "/companies/{company_id}/domains/{domain_id}/email/configurations",
    response_model=list[EmailConfigResponse],
)
async def list_email_configurations(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("email.configuration.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[EmailConfigResponse]:
    await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    rows = (
        await db.execute(
            select(EmailDomainConfiguration)
            .where(EmailDomainConfiguration.domain_id == domain_id)
            .order_by(EmailDomainConfiguration.created_at.desc())
        )
    ).scalars().all()
    return [EmailConfigResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/companies/{company_id}/domains/{domain_id}/email/configurations/{configuration_id}/verify",
    response_model=EmailConfigResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def verify_email_configuration(
    company_id: uuid.UUID,
    domain_id: uuid.UUID,
    configuration_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("email.configuration.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmailConfigResponse:
    company, domain = await _get_scoped_company_and_domain(company_id, domain_id, current_user, db)
    config = (
        await db.execute(
            select(EmailDomainConfiguration).where(
                EmailDomainConfiguration.id == configuration_id,
                EmailDomainConfiguration.domain_id == domain_id,
            )
        )
    ).scalar_one_or_none()
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Email configuration not found"
        )
    updated = await email_config_service.verify_email_domain(
        db,
        company=company,
        domain=domain,
        config=config,
        settings=settings,
        actor_user_id=current_user.id,
    )
    return EmailConfigResponse.model_validate(updated, from_attributes=True)
