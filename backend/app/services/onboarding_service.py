import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.models.company import Company
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyConsent,
    CompanyDocument,
    CompanyOnboarding,
    CompanyRepresentative,
)
from app.services.audit_service import record_audit_event
from app.services.company_lifecycle_service import (
    ensure_company_not_blocked,
    transition_company_lifecycle,
)
from app.services.storage_service import private_storage, validate_file_content

AUTHORIZATION_TEMPLATE_VERSION = "2026-12.v1"

AUTHORIZATION_SCOPE_DEFINITIONS: list[dict[str, str]] = [
    {
        "scope_code": "COMPANY_DATA_PROCESSING",
        "title": "Company Data Processing",
        "description": "Allow the platform to process verified company registration details for onboarding.",
    },
    {
        "scope_code": "COMPANY_DATA_STORAGE",
        "title": "Company Data Storage",
        "description": "Allow secure storage of company records and submitted verification documents.",
    },
    {
        "scope_code": "DOMAIN_MANAGEMENT",
        "title": "Domain Management",
        "description": "Authorize future domain registration and management on behalf of the company.",
    },
    {
        "scope_code": "DNS_CONFIGURATION",
        "title": "DNS Configuration",
        "description": "Authorize future DNS record configuration for verified company domains.",
    },
    {
        "scope_code": "BUSINESS_EMAIL_CONFIGURATION",
        "title": "Business Email Configuration",
        "description": "Authorize future provisioning of company-owned business email mailboxes.",
    },
    {
        "scope_code": "JOB_DATA_PROCESSING",
        "title": "Job Data Processing",
        "description": "Allow processing of company job requisitions and role metadata.",
    },
    {
        "scope_code": "JOB_CREATION",
        "title": "Job Creation",
        "description": "Authorize creation of draft job postings for internal review.",
    },
    {
        "scope_code": "JOB_MODIFICATION",
        "title": "Job Modification",
        "description": "Authorize editing and updating existing company job drafts.",
    },
    {
        "scope_code": "JOB_PUBLICATION",
        "title": "Job Publication",
        "description": "Authorize publishing approved job postings to supported job boards.",
    },
    {
        "scope_code": "INDEED_DATA_SHARING",
        "title": "Indeed Data Sharing",
        "description": "Authorize sharing approved employer and job data with Indeed ATS integrations.",
    },
    {
        "scope_code": "AI_ASSISTED_JOB_MODIFICATION",
        "title": "AI-Assisted Job Modification",
        "description": "Explicitly authorize AI-assisted drafting or modification of job descriptions.",
    },
]

VALID_SCOPE_CODES = {s["scope_code"] for s in AUTHORIZATION_SCOPE_DEFINITIONS}

SAMPLE_CONSENT_TEXT = (
    "[SAMPLE TEMPLATE - REQUIRES LEGAL REVIEW BEFORE PRODUCTION USE] "
    "By submitting this authorization request, the named representative confirms they have "
    "authority to act for the company and explicitly consents only to the individually selected "
    "operational scopes under version 2026-12.v1. Consent may be withdrawn and scopes may be "
    "revoked at any time."
)


class OnboardingService:
    """Manages representatives, documents, authorizations, consents, and onboarding."""

    async def add_representative(
        self,
        db: AsyncSession,
        *,
        company: Company,
        user_id: uuid.UUID | None,
        full_name: str,
        business_email: str,
        job_title: str,
        phone_number: str | None,
        representative_type: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyRepresentative:
        ensure_company_not_blocked(company)
        rep = CompanyRepresentative(
            company_id=company.id,
            user_id=user_id,
            full_name=full_name.strip(),
            business_email=business_email.strip().lower(),
            job_title=job_title.strip(),
            phone_number=phone_number.strip() if phone_number else None,
            representative_type=representative_type,
            identity_verification_status="PENDING",
            authority_verification_status="PENDING",
        )
        db.add(rep)
        await db.flush()
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.representative.added",
            resource_type="company_representative",
            resource_id=str(rep.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "type": representative_type},
        )
        await db.commit()
        await db.refresh(rep)
        return rep

    async def review_representative(
        self,
        db: AsyncSession,
        *,
        company: Company,
        rep: CompanyRepresentative,
        decision: str,
        notes: str,
        reviewer_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyRepresentative:
        ensure_company_not_blocked(company)
        if decision not in {"APPROVED", "REJECTED"}:
            raise AppException(
                "Decision must be APPROVED or REJECTED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not notes.strip():
            raise AppException("Review notes are required", status_code=status.HTTP_400_BAD_REQUEST)

        rep.authority_verification_status = decision
        rep.identity_verification_status = "VERIFIED" if decision == "APPROVED" else "REJECTED"
        rep.verification_notes = notes.strip()
        rep.reviewed_by = reviewer_id
        rep.reviewed_at = datetime.now(UTC)

        await record_audit_event(
            db,
            actor_user_id=reviewer_id,
            action=f"company.representative.{decision.lower()}",
            resource_type="company_representative",
            resource_id=str(rep.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": notes.strip()},
        )
        await db.commit()
        await db.refresh(rep)
        return rep

    async def upload_document(
        self,
        db: AsyncSession,
        *,
        company: Company,
        uploaded_by: uuid.UUID,
        document_type: str,
        filename: str,
        mime_type: str,
        content: bytes,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyDocument:
        ensure_company_not_blocked(company)
        checksum = validate_file_content(content=content, mime_type=mime_type)
        storage_key = private_storage.save_file(
            company_id=company.id, filename=filename, content=content
        )

        doc = CompanyDocument(
            company_id=company.id,
            uploaded_by=uploaded_by,
            document_type=document_type,
            original_filename=filename[:255],
            storage_key=storage_key,
            mime_type=mime_type.lower(),
            file_size=len(content),
            checksum_sha256=checksum,
            document_status="UPLOADED",
        )
        db.add(doc)
        await db.flush()
        await record_audit_event(
            db,
            actor_user_id=uploaded_by,
            action="company.document.uploaded",
            resource_type="company_document",
            resource_id=str(doc.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "document_type": document_type},
        )
        await db.commit()
        await db.refresh(doc)
        return doc

    async def review_document(
        self,
        db: AsyncSession,
        *,
        company: Company,
        doc: CompanyDocument,
        decision: str,
        reason: str | None,
        reviewer_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyDocument:
        ensure_company_not_blocked(company)
        if decision not in {"ACCEPTED", "REJECTED"}:
            raise AppException(
                "Decision must be ACCEPTED or REJECTED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if decision == "REJECTED" and not (reason and reason.strip()):
            raise AppException(
                "Rejection reason is required", status_code=status.HTTP_400_BAD_REQUEST
            )

        doc.document_status = decision
        doc.reviewed_by = reviewer_id
        doc.reviewed_at = datetime.now(UTC)
        doc.rejection_reason = reason.strip() if reason else None

        await record_audit_event(
            db,
            actor_user_id=reviewer_id,
            action=f"company.document.{decision.lower()}",
            resource_type="company_document",
            resource_id=str(doc.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": doc.rejection_reason},
        )
        await db.commit()
        await db.refresh(doc)
        return doc

    async def request_authorization(
        self,
        db: AsyncSession,
        *,
        company: Company,
        representative: CompanyRepresentative,
        selected_scopes: list[str],
        consent_accepted: bool,
        consent_version: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyAuthorization:
        ensure_company_not_blocked(company)

        if company.lifecycle_status not in {
            "VERIFIED",
            "AUTHORIZATION_PENDING",
            "AUTHORIZATION_REJECTED",
            "AUTHORIZED",
        }:
            raise AppException(
                "Company must be verified before requesting authorization",
                status_code=status.HTTP_409_CONFLICT,
            )
        if representative.authority_verification_status != "APPROVED":
            raise AppException(
                "Representative authority must be approved before requesting authorization",
                status_code=status.HTTP_409_CONFLICT,
            )
        if not selected_scopes:
            raise AppException(
                "At least one authorization scope must be explicitly selected",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        invalid = [s for s in selected_scopes if s not in VALID_SCOPE_CODES]
        if invalid:
            raise AppException(
                f"Invalid scope codes: {', '.join(invalid)}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not consent_accepted:
            raise AppException(
                "Explicit consent acceptance is required",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        auth_ref = f"AUTH-{uuid.uuid4().hex[:10].upper()}"
        auth = CompanyAuthorization(
            company_id=company.id,
            representative_id=representative.id,
            authorization_reference=auth_ref,
            authorization_status="PENDING",
            authorization_version=consent_version or AUTHORIZATION_TEMPLATE_VERSION,
        )
        db.add(auth)
        await db.flush()

        for scope_code in sorted(set(selected_scopes)):
            db.add(
                AuthorizationScope(
                    authorization_id=auth.id,
                    scope_code=scope_code,
                    is_granted=False,
                )
            )

        now = datetime.now(UTC)
        consent = CompanyConsent(
            company_id=company.id,
            representative_id=representative.id,
            authorization_id=auth.id,
            consent_type="DATA_AND_SERVICE_AUTHORIZATION",
            consent_version=consent_version or AUTHORIZATION_TEMPLATE_VERSION,
            consent_status="ACCEPTED",
            consent_text_snapshot=SAMPLE_CONSENT_TEXT,
            accepted_at=now,
            ip_address=ip_address,
            user_agent=user_agent[:512] if user_agent else None,
        )
        db.add(consent)

        if company.lifecycle_status != "AUTHORIZATION_PENDING":
            await transition_company_lifecycle(
                db,
                company=company,
                target_status="AUTHORIZATION_PENDING",
                actor_user_id=actor_user_id,
                reason=f"Authorization {auth_ref} requested",
                ip_address=ip_address,
                user_agent=user_agent,
            )

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.authorization.requested",
            resource_type="company_authorization",
            resource_id=auth_ref,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "scopes": sorted(set(selected_scopes))},
        )
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.consent.accepted",
            resource_type="company_consent",
            resource_id=auth_ref,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "version": consent.consent_version},
        )
        await db.commit()
        await db.refresh(auth)
        return auth

    async def review_authorization(
        self,
        db: AsyncSession,
        *,
        company: Company,
        auth: CompanyAuthorization,
        decision: str,
        notes: str,
        reviewer_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyAuthorization:
        ensure_company_not_blocked(company)
        if decision not in {"APPROVED", "REJECTED"}:
            raise AppException(
                "Decision must be APPROVED or REJECTED",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if not notes.strip():
            raise AppException("Review notes are required", status_code=status.HTTP_400_BAD_REQUEST)

        rep = (
            await db.execute(
                select(CompanyRepresentative).where(
                    CompanyRepresentative.id == auth.representative_id
                )
            )
        ).scalar_one()
        if rep.user_id is not None and rep.user_id == reviewer_id:
            raise AppException(
                "A company representative cannot approve their own authorization request",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        now = datetime.now(UTC)
        auth.authorization_status = decision
        auth.review_notes = notes.strip()
        auth.reviewed_by = reviewer_id
        auth.reviewed_at = now

        if decision == "APPROVED":
            auth.authorized_at = now
            auth.valid_from = now
            for scope in auth.scopes:
                scope.is_granted = True
                scope.granted_at = now
            target_lifecycle = "AUTHORIZED"
        else:
            target_lifecycle = "AUTHORIZATION_REJECTED"

        await transition_company_lifecycle(
            db,
            company=company,
            target_status=target_lifecycle,
            actor_user_id=reviewer_id,
            reason=notes.strip(),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await record_audit_event(
            db,
            actor_user_id=reviewer_id,
            action=f"company.authorization.{decision.lower()}",
            resource_type="company_authorization",
            resource_id=auth.authorization_reference,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": notes.strip()},
        )
        await db.commit()
        await db.refresh(auth)
        return auth

    async def revoke_authorization(
        self,
        db: AsyncSession,
        *,
        company: Company,
        auth: CompanyAuthorization,
        reason: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyAuthorization:
        if not reason.strip():
            raise AppException(
                "Revocation reason is required", status_code=status.HTTP_400_BAD_REQUEST
            )
        now = datetime.now(UTC)
        auth.authorization_status = "REVOKED"
        auth.revoked_at = now
        auth.revoked_by = actor_user_id
        auth.revocation_reason = reason.strip()
        for scope in auth.scopes:
            if scope.revoked_at is None:
                scope.is_granted = False
                scope.revoked_at = now

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.authorization.revoked",
            resource_type="company_authorization",
            resource_id=auth.authorization_reference,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": reason.strip()},
        )
        await db.commit()
        await db.refresh(auth)
        return auth

    async def revoke_scope(
        self,
        db: AsyncSession,
        *,
        company: Company,
        auth: CompanyAuthorization,
        scope_code: str,
        reason: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthorizationScope:
        target = next((s for s in auth.scopes if s.scope_code == scope_code), None)
        if target is None:
            raise AppException("Scope not found on authorization", status_code=status.HTTP_404_NOT_FOUND)
        target.is_granted = False
        target.revoked_at = datetime.now(UTC)
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.authorization.scope_revoked",
            resource_type="authorization_scope",
            resource_id=f"{auth.authorization_reference}:{scope_code}",
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": reason.strip()},
        )
        await db.commit()
        await db.refresh(target)
        return target

    async def withdraw_consent(
        self,
        db: AsyncSession,
        *,
        company: Company,
        consent: CompanyConsent,
        reason: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyConsent:
        if not reason.strip():
            raise AppException(
                "Withdrawal reason is required", status_code=status.HTTP_400_BAD_REQUEST
            )
        consent.consent_status = "WITHDRAWN"
        consent.withdrawn_at = datetime.now(UTC)
        consent.withdrawal_reason = reason.strip()

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.consent.withdrawn",
            resource_type="company_consent",
            resource_id=str(consent.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id), "reason": reason.strip()},
        )
        await db.commit()
        await db.refresh(consent)
        return consent

    async def compute_checklist(self, db: AsyncSession, company: Company) -> dict[str, bool]:
        reps = (
            await db.execute(
                select(CompanyRepresentative).where(
                    CompanyRepresentative.company_id == company.id,
                    CompanyRepresentative.authority_verification_status == "APPROVED",
                )
            )
        ).scalars().all()
        docs = (
            await db.execute(
                select(CompanyDocument).where(
                    CompanyDocument.company_id == company.id,
                    CompanyDocument.document_status == "ACCEPTED",
                )
            )
        ).scalars().all()
        auths = (
            await db.execute(
                select(CompanyAuthorization).where(
                    CompanyAuthorization.company_id == company.id,
                    CompanyAuthorization.authorization_status == "APPROVED",
                    CompanyAuthorization.revoked_at.is_(None),
                )
            )
        ).scalars().all()
        consents = (
            await db.execute(
                select(CompanyConsent).where(
                    CompanyConsent.company_id == company.id,
                    CompanyConsent.consent_status == "ACCEPTED",
                )
            )
        ).scalars().all()

        return {
            "company_verified": company.lifecycle_status
            in {"VERIFIED", "AUTHORIZATION_PENDING", "AUTHORIZED", "ONBOARDED", "ACTIVE_PAID_CLIENT"},
            "representative_approved": len(reps) > 0,
            "documents_accepted": len(docs) > 0,
            "authorization_approved": len(auths) > 0,
            "consent_accepted": len(consents) > 0,
        }

    async def get_or_start_onboarding(
        self,
        db: AsyncSession,
        *,
        company: Company,
        actor_user_id: uuid.UUID,
        start_if_missing: bool = True,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyOnboarding:
        onboarding = (
            await db.execute(
                select(CompanyOnboarding).where(CompanyOnboarding.company_id == company.id)
            )
        ).scalar_one_or_none()
        checklist = await self.compute_checklist(db, company)

        if onboarding is None:
            if not start_if_missing:
                raise AppException("Onboarding not started", status_code=status.HTTP_404_NOT_FOUND)
            ref = f"ONB-{uuid.uuid4().hex[:10].upper()}"
            onboarding = CompanyOnboarding(
                company_id=company.id,
                onboarding_reference=ref,
                onboarding_status="IN_PROGRESS",
                assigned_to=actor_user_id,
                checklist_json=checklist,
                started_at=datetime.now(UTC),
            )
            db.add(onboarding)
            await record_audit_event(
                db,
                actor_user_id=actor_user_id,
                action="company.onboarding.started",
                resource_type="company_onboarding",
                resource_id=ref,
                ip_address=ip_address,
                user_agent=user_agent,
                metadata={"company_id": str(company.id)},
            )
            await db.commit()
            await db.refresh(onboarding)
        else:
            onboarding.checklist_json = checklist
            await db.commit()
            await db.refresh(onboarding)
        return onboarding

    async def complete_onboarding(
        self,
        db: AsyncSession,
        *,
        company: Company,
        notes: str | None,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> CompanyOnboarding:
        ensure_company_not_blocked(company)
        onboarding = await self.get_or_start_onboarding(
            db, company=company, actor_user_id=actor_user_id, start_if_missing=True
        )
        checklist = await self.compute_checklist(db, company)
        onboarding.checklist_json = checklist

        missing = [k for k, ok in checklist.items() if not ok]
        if missing:
            raise AppException(
                f"Cannot complete onboarding; missing requirements: {', '.join(missing)}",
                status_code=status.HTTP_409_CONFLICT,
            )

        await transition_company_lifecycle(
            db,
            company=company,
            target_status="ONBOARDED",
            actor_user_id=actor_user_id,
            reason=notes or "Onboarding requirements satisfied",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        onboarding.onboarding_status = "COMPLETED"
        onboarding.completed_at = datetime.now(UTC)
        onboarding.completion_notes = notes.strip() if notes else None

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.onboarding.completed",
            resource_type="company_onboarding",
            resource_id=onboarding.onboarding_reference,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"company_id": str(company.id)},
        )
        await db.commit()
        await db.refresh(onboarding)
        return onboarding

    async def activate_company(
        self,
        db: AsyncSession,
        *,
        company: Company,
        payment_verified: bool,
        reason: str,
        actor_user_id: uuid.UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> Company:
        ensure_company_not_blocked(company)
        if company.lifecycle_status != "ONBOARDED":
            raise AppException(
                "Company must be ONBOARDED before activation",
                status_code=status.HTTP_409_CONFLICT,
            )
        if not payment_verified:
            raise AppException(
                "Verified commercial/payment activation confirmation is required",
                status_code=status.HTTP_409_CONFLICT,
            )
        await transition_company_lifecycle(
            db,
            company=company,
            target_status="ACTIVE_PAID_CLIENT",
            actor_user_id=actor_user_id,
            reason=reason.strip(),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="company.activated",
            resource_type="company",
            resource_id=str(company.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"reason": reason.strip()},
        )
        await db.commit()
        await db.refresh(company)
        return company


onboarding_service = OnboardingService()
