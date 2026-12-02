import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppException
from app.integrations.domains.base import BaseDNSProviderAdapter
from app.integrations.domains.registry import get_dns_adapter
from app.integrations.domains.secrets import secrets_manager
from app.models.company import Company
from app.models.domain import (
    Domain,
    DomainOwnershipVerification,
    DomainProviderConnection,
)
from app.services.audit_service import record_audit_event
from app.services.domain_authz_guard import require_company_domain_scopes
from app.services.domain_validation import normalize_and_validate_domain


def _ensure_aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class DomainService:
    """Manages domain registration/connection, ownership verification, and provider links."""

    async def add_domain(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain_name: str,
        registrar_name: str | None,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> Domain:
        await require_company_domain_scopes(
            db,
            company=company,
            required_scopes=["COMPANY_DATA_PROCESSING", "COMPANY_DATA_STORAGE", "DOMAIN_MANAGEMENT"],
        )

        normalized = normalize_and_validate_domain(domain_name)
        existing = (
            await db.execute(select(Domain).where(Domain.normalized_domain_name == normalized))
        ).scalar_one_or_none()
        if existing is not None:
            raise AppException(
                "Domain is already registered or managed on the platform",
                status_code=status.HTTP_409_CONFLICT,
            )

        domain = Domain(
            company_id=company.id,
            domain_name=domain_name.strip(),
            normalized_domain_name=normalized,
            registrar_name=registrar_name,
            domain_status="OWNERSHIP_VERIFICATION_REQUIRED",
            ownership_verification_status="PENDING",
            management_status="UNMANAGED",
        )
        db.add(domain)
        await db.flush()

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="domain.created",
            resource_type="domain",
            resource_id=str(domain.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "domain": normalized},
        )
        await db.commit()
        await db.refresh(domain)
        return domain

    async def create_ownership_challenge(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        settings: Settings,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> DomainOwnershipVerification:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DOMAIN_MANAGEMENT"]
        )

        token = secrets.token_urlsafe(24)
        challenge_value = f"ajpe-verify={token}"
        token_hash = hashlib.sha256(f"{domain.id}:{token}".encode()).hexdigest()
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=settings.DOMAIN_VERIFICATION_TTL_SECONDS)

        challenge = DomainOwnershipVerification(
            domain_id=domain.id,
            verification_method="DNS_TXT",
            challenge_token_hash=token_hash,
            challenge_value=challenge_value,
            verification_status="PENDING",
            requested_at=now,
            expires_at=expires_at,
        )
        db.add(challenge)
        domain.domain_status = "OWNERSHIP_VERIFICATION_IN_PROGRESS"

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="domain.ownership_challenge_issued",
            resource_type="domain_ownership_verification",
            resource_id=str(domain.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "domain": domain.normalized_domain_name},
        )
        await db.commit()
        await db.refresh(challenge)
        return challenge

    async def check_ownership_verification(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        actor_user_id: uuid.UUID,
        observed_txt_records: list[str] | None = None,
        dns_adapter: BaseDNSProviderAdapter | None = None,
        settings: Settings | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> DomainOwnershipVerification:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DOMAIN_MANAGEMENT"]
        )

        challenge = (
            await db.execute(
                select(DomainOwnershipVerification)
                .where(DomainOwnershipVerification.domain_id == domain.id)
                .order_by(DomainOwnershipVerification.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if challenge is None:
            raise AppException(
                "No ownership verification challenge found for this domain",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = datetime.now(UTC)
        challenge.last_checked_at = now
        challenge.attempt_count += 1

        if challenge.attempt_count > 20:
            challenge.verification_status = "FAILED"
            challenge.failure_reason = "Maximum verification attempts exceeded"
            await db.commit()
            return challenge

        if _ensure_aware(challenge.expires_at) <= now:
            challenge.verification_status = "EXPIRED"
            challenge.failure_reason = "Verification challenge expired"
            await db.commit()
            return challenge

        matched = False
        if observed_txt_records is not None:
            matched = any(challenge.challenge_value in val for val in observed_txt_records)
        elif dns_adapter is not None and domain.dns_zone_reference:
            matched = await dns_adapter.verify_record(
                domain.dns_zone_reference,
                "TXT",
                domain.normalized_domain_name,
                challenge.challenge_value,
                "",
            )
        elif settings is not None:
            adapter = get_dns_adapter(domain.dns_provider or settings.DNS_PROVIDER, settings)
            if domain.dns_zone_reference:
                matched = await adapter.verify_record(
                    domain.dns_zone_reference,
                    "TXT",
                    domain.normalized_domain_name,
                    challenge.challenge_value,
                    "",
                )

        if matched:
            challenge.verification_status = "VERIFIED"
            challenge.verified_at = now
            challenge.failure_reason = None
            domain.ownership_verification_status = "VERIFIED"
            domain.domain_status = "OWNERSHIP_VERIFIED"
            action = "domain.ownership_verified"
        else:
            challenge.failure_reason = "Expected DNS TXT challenge value not observed yet"
            action = "domain.ownership_check_pending"

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action=action,
            resource_type="domain",
            resource_id=str(domain.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "verified": matched},
        )
        await db.commit()
        await db.refresh(challenge)
        return challenge

    async def connect_provider(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        provider_type: str,
        provider_name: str,
        raw_api_token: str,
        external_account_reference: str | None,
        settings: Settings,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> DomainProviderConnection:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DOMAIN_MANAGEMENT"]
        )
        if domain.ownership_verification_status != "VERIFIED":
            raise AppException(
                "Domain ownership must be VERIFIED before connecting a provider",
                status_code=status.HTTP_409_CONFLICT,
            )

        cred_ref = secrets_manager.store_secret(
            scope=f"{company.id}_{provider_name.lower()}",
            raw_secret=raw_api_token or "mock-token",
        )

        zone_ref = domain.dns_zone_reference
        if provider_type == "DNS":
            adapter = get_dns_adapter(provider_name, settings)
            await adapter.connect_account(cred_ref)
            zones = await adapter.list_zones(domain.normalized_domain_name, cred_ref)
            if zones:
                zone_ref = zones[0]["id"]
            domain.dns_provider = provider_name.lower()
            domain.dns_zone_reference = zone_ref
            domain.domain_status = "PROVIDER_CONNECTED"
            domain.management_status = "MANAGED"

        conn = DomainProviderConnection(
            company_id=company.id,
            domain_id=domain.id,
            provider_type=provider_type,
            provider_name=provider_name.lower(),
            external_account_reference=external_account_reference,
            connection_status="CONNECTED",
            credential_reference=cred_ref,
            granted_permissions=[provider_type],
            last_checked_at=datetime.now(UTC),
        )
        db.add(conn)
        await db.flush()

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="domain.provider_connected",
            resource_type="domain_provider_connection",
            resource_id=str(conn.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "provider": provider_name},
        )
        await db.commit()
        await db.refresh(conn)
        return conn

    async def disconnect_domain(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        reason: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> Domain:
        now = datetime.now(UTC)
        conns = (
            await db.execute(
                select(DomainProviderConnection).where(
                    DomainProviderConnection.domain_id == domain.id,
                    DomainProviderConnection.connection_status == "CONNECTED",
                )
            )
        ).scalars().all()
        for conn in conns:
            secrets_manager.revoke_secret(conn.credential_reference)
            conn.connection_status = "DISCONNECTED"
            conn.disconnected_at = now

        domain.domain_status = "DISCONNECTED"
        domain.management_status = "DISCONNECTED"

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="domain.disconnected",
            resource_type="domain",
            resource_id=str(domain.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": reason},
        )
        await db.commit()
        await db.refresh(domain)
        return domain


domain_service = DomainService()
