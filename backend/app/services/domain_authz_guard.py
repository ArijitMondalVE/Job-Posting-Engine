from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.company import Company
from app.models.onboarding import CompanyAuthorization
from app.services.company_lifecycle_service import ensure_company_not_blocked


async def require_company_domain_scopes(
    db: AsyncSession,
    *,
    company: Company,
    required_scopes: list[str],
) -> CompanyAuthorization:
    """
    Enforce Phase 4 company lifecycle, active authorization, and explicit scope grants.

    Never infers one scope from another.
    """
    ensure_company_not_blocked(company)
    if company.lifecycle_status not in {
        "VERIFIED",
        "AUTHORIZED",
        "ONBOARDED",
        "ACTIVE_PAID_CLIENT",
    }:
        raise AppException(
            f"Company lifecycle status '{company.lifecycle_status}' does not permit domain operations",
            status_code=status.HTTP_409_CONFLICT,
        )

    now = datetime.now(UTC)
    auths = (
        await db.execute(
            select(CompanyAuthorization)
            .where(
                CompanyAuthorization.company_id == company.id,
                CompanyAuthorization.authorization_status == "APPROVED",
                CompanyAuthorization.revoked_at.is_(None),
            )
            .order_by(CompanyAuthorization.authorized_at.desc())
        )
    ).scalars().all()

    for auth in auths:
        if auth.valid_until is not None:
            valid_until = (
                auth.valid_until.replace(tzinfo=UTC)
                if auth.valid_until.tzinfo is None
                else auth.valid_until
            )
            if valid_until <= now:
                continue
        granted = {
            s.scope_code for s in auth.scopes if s.is_granted and s.revoked_at is None
        }
        if all(req in granted for req in required_scopes):
            return auth

    raise AppException(
        f"Missing active company authorization for required scopes: {', '.join(required_scopes)}",
        status_code=status.HTTP_403_FORBIDDEN,
    )
