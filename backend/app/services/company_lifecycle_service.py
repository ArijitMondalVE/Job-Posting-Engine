import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.company import Company
from app.services.audit_service import record_audit_event

LIFECYCLE_STATUSES = (
    "DISCOVERED",
    "VERIFICATION_PENDING",
    "VERIFIED",
    "VERIFICATION_FAILED",
    "VERIFICATION_REQUIRES_REVIEW",
    "AUTHORIZATION_PENDING",
    "AUTHORIZED",
    "AUTHORIZATION_REJECTED",
    "ONBOARDED",
    "ACTIVE_PAID_CLIENT",
    "SUSPENDED",
    "OPTED_OUT",
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "DISCOVERED": {"VERIFICATION_PENDING", "SUSPENDED", "OPTED_OUT"},
    "VERIFICATION_PENDING": {
        "VERIFIED",
        "VERIFICATION_FAILED",
        "VERIFICATION_REQUIRES_REVIEW",
        "SUSPENDED",
        "OPTED_OUT",
    },
    "VERIFICATION_FAILED": {"VERIFICATION_PENDING", "SUSPENDED", "OPTED_OUT"},
    "VERIFICATION_REQUIRES_REVIEW": {
        "VERIFIED",
        "VERIFICATION_FAILED",
        "VERIFICATION_PENDING",
        "SUSPENDED",
        "OPTED_OUT",
    },
    "VERIFIED": {"AUTHORIZATION_PENDING", "VERIFICATION_PENDING", "SUSPENDED", "OPTED_OUT"},
    "AUTHORIZATION_PENDING": {
        "AUTHORIZED",
        "AUTHORIZATION_REJECTED",
        "SUSPENDED",
        "OPTED_OUT",
    },
    "AUTHORIZATION_REJECTED": {"AUTHORIZATION_PENDING", "SUSPENDED", "OPTED_OUT"},
    "AUTHORIZED": {"ONBOARDED", "AUTHORIZATION_PENDING", "SUSPENDED", "OPTED_OUT"},
    "ONBOARDED": {"ACTIVE_PAID_CLIENT", "SUSPENDED", "OPTED_OUT"},
    "ACTIVE_PAID_CLIENT": {"SUSPENDED", "OPTED_OUT"},
    "SUSPENDED": {"VERIFICATION_PENDING"},
    "OPTED_OUT": set(),
}


def ensure_company_not_blocked(company: Company) -> None:
    """Reject operational workflow steps for SUSPENDED or OPTED_OUT companies."""
    if company.lifecycle_status in {"SUSPENDED", "OPTED_OUT"}:
        raise AppException(
            f"Company is {company.lifecycle_status} and cannot perform this operation",
            status_code=status.HTTP_403_FORBIDDEN,
        )


async def transition_company_lifecycle(
    db: AsyncSession,
    *,
    company: Company,
    target_status: str,
    actor_user_id: uuid.UUID | None,
    reason: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> Company:
    """Validate and execute a controlled company lifecycle state transition."""
    current = company.lifecycle_status
    if target_status not in LIFECYCLE_STATUSES:
        raise AppException(
            f"Unknown lifecycle status: {target_status}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if current == target_status:
        return company

    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target_status not in allowed:
        raise AppException(
            f"Invalid lifecycle transition from {current} to {target_status}",
            status_code=status.HTTP_409_CONFLICT,
        )

    if target_status in {
        "VERIFICATION_FAILED",
        "AUTHORIZATION_REJECTED",
        "SUSPENDED",
        "OPTED_OUT",
    } and not (reason and reason.strip()):
        raise AppException(
            f"A reason is required when transitioning to {target_status}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    now = datetime.now(UTC)
    company.lifecycle_status = target_status
    company.lifecycle_status_updated_at = now
    company.lifecycle_status_reason = reason.strip() if reason else None

    await record_audit_event(
        db,
        actor_user_id=actor_user_id,
        action="company.lifecycle_transition",
        resource_type="company",
        resource_id=str(company.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "previous_status": current,
            "new_status": target_status,
            "reason": company.lifecycle_status_reason,
        },
    )
    return company
