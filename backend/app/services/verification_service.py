import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppException
from app.integrations.registries.base import BaseRegistryAdapter, RegistryProviderError
from app.integrations.registries.registry_factory import get_registry_adapter
from app.models.company import Company, RegistrySource
from app.models.onboarding import CompanyVerification
from app.services.audit_service import record_audit_event
from app.services.company_lifecycle_service import (
    ensure_company_not_blocked,
    transition_company_lifecycle,
)


def _norm(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


class CompanyVerificationService:
    """Verifies discovered companies against official registers and human review."""

    async def start_verification(
        self,
        db: AsyncSession,
        *,
        company: Company,
        settings: Settings,
        actor_user_id: uuid.UUID,
        adapter: BaseRegistryAdapter | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyVerification:
        ensure_company_not_blocked(company)

        if company.lifecycle_status in {
            "DISCOVERED",
            "VERIFICATION_FAILED",
            "VERIFICATION_REQUIRES_REVIEW",
            "VERIFIED",
        }:
            await transition_company_lifecycle(
                db,
                company=company,
                target_status="VERIFICATION_PENDING",
                actor_user_id=actor_user_id,
                reason="Registry verification initiated",
                ip_address=ip_address,
                user_agent=user_agent,
            )

        source = (
            await db.execute(select(RegistrySource).where(RegistrySource.id == company.source_id))
        ).scalar_one()
        resolved_adapter = adapter or get_registry_adapter(source.code, settings)
        meta = resolved_adapter.get_source_metadata()

        verification_ref = f"VER-{uuid.uuid4().hex[:10].upper()}"
        matched_fields: list[str] = []
        mismatches: list[dict[str, str]] = []
        missing_fields: list[str] = []
        snapshot_data: dict = {}
        payload_hash: str | None = None
        outcome = "REQUIRES_REVIEW"
        notes = ""

        try:
            details = await resolved_adapter.get_company_details(
                company.registration_number,
                correlation_id=verification_ref,
            )
            snapshot_data = details.model_dump(mode="json")
            payload_hash = details.payload_hash

            if _norm(details.registration_number) == _norm(company.registration_number):
                matched_fields.append("registration_number")
            else:
                mismatches.append(
                    {
                        "field": "registration_number",
                        "stored": company.registration_number,
                        "registry": details.registration_number,
                    }
                )

            if _norm(details.legal_name) == _norm(company.legal_name):
                matched_fields.append("legal_name")
            else:
                mismatches.append(
                    {
                        "field": "legal_name",
                        "stored": company.legal_name,
                        "registry": details.legal_name,
                    }
                )

            reg_status = _norm(details.company_status)
            if reg_status == "active":
                matched_fields.append("company_status")
            else:
                mismatches.append(
                    {
                        "field": "company_status",
                        "stored": company.company_status,
                        "registry": details.company_status,
                    }
                )

            if details.registered_address:
                if company.registered_address and _norm(details.registered_address) != _norm(
                    company.registered_address
                ):
                    mismatches.append(
                        {
                            "field": "registered_address",
                            "stored": company.registered_address,
                            "registry": details.registered_address,
                        }
                    )
                else:
                    matched_fields.append("registered_address")
            else:
                missing_fields.append("registered_address")

            if any(m["field"] == "registration_number" for m in mismatches) or reg_status in {
                "dissolved",
                "liquidation",
                "closed",
            }:
                outcome = "FAILED"
                notes = "Material verification failure (registration number or inactive company status)."
            elif mismatches or missing_fields or not meta.is_live_operational:
                outcome = "REQUIRES_REVIEW"
                notes = (
                    "Manual review required due to mismatches, missing fields, or non-live mock source."
                )
            else:
                outcome = "VERIFIED"
                notes = "Automated official registry checks passed."
        except RegistryProviderError as exc:
            outcome = "REQUIRES_REVIEW"
            notes = f"Registry check could not complete ({exc.code}); routed to manual review."

        record = CompanyVerification(
            company_id=company.id,
            verification_reference=verification_ref,
            verification_status=outcome,
            verification_type="OFFICIAL_REGISTRY",
            registry_source_id=source.id,
            registration_number_checked=company.registration_number,
            legal_name_checked=company.legal_name,
            company_status_checked=snapshot_data.get("company_status")
            if snapshot_data
            else company.company_status,
            registered_address_checked=snapshot_data.get("registered_address")
            if snapshot_data
            else company.registered_address,
            registry_data_snapshot={
                "matched_fields": matched_fields,
                "mismatches": mismatches,
                "missing_fields": missing_fields,
                "is_live_source": meta.is_live_operational,
                "registry_snapshot": snapshot_data,
            },
            registry_data_hash=payload_hash,
            verification_method="automated_registry_check",
            verification_notes=notes,
        )
        db.add(record)

        target_lifecycle = {
            "VERIFIED": "VERIFIED",
            "FAILED": "VERIFICATION_FAILED",
            "REQUIRES_REVIEW": "VERIFICATION_REQUIRES_REVIEW",
        }[outcome]
        await transition_company_lifecycle(
            db,
            company=company,
            target_status=target_lifecycle,
            actor_user_id=actor_user_id,
            reason=notes,
            ip_address=ip_address,
            user_agent=user_agent,
        )

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action=f"company.verification.{outcome.lower()}",
            resource_type="company_verification",
            resource_id=verification_ref,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "outcome": outcome},
        )
        await db.commit()
        await db.refresh(record)
        return record

    async def review_verification(
        self,
        db: AsyncSession,
        *,
        company: Company,
        verification: CompanyVerification,
        decision: str,
        reason: str,
        reviewer_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyVerification:
        ensure_company_not_blocked(company)
        if decision not in {"VERIFIED", "FAILED"}:
            raise AppException(
                "Decision must be VERIFIED or FAILED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not reason.strip():
            raise AppException(
                "A review reason is required",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        now = datetime.now(UTC)
        verification.verification_status = decision
        verification.verification_notes = reason.strip()
        verification.reviewed_by = reviewer_id
        verification.reviewed_at = now

        target_lifecycle = "VERIFIED" if decision == "VERIFIED" else "VERIFICATION_FAILED"
        await transition_company_lifecycle(
            db,
            company=company,
            target_status=target_lifecycle,
            actor_user_id=reviewer_id,
            reason=reason.strip(),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await record_audit_event(
            db,
            actor_user_id=reviewer_id,
            action="company.verification.manual_review",
            resource_type="company_verification",
            resource_id=verification.verification_reference,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={
                "company_id": str(company.id),
                "decision": decision,
                "reason": reason.strip(),
            },
        )
        await db.commit()
        await db.refresh(verification)
        return verification


company_verification_service = CompanyVerificationService()
