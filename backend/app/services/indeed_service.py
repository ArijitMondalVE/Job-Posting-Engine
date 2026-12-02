import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppException
from app.integrations.indeed.adapters.job_sync_adapter import (
    BaseIndeedJobSyncAdapter,
    IndeedJobSyncAdapter,
    MockIndeedJobSyncAdapter,
)
from app.integrations.indeed.auth import IndeedOAuthClient
from app.integrations.indeed.client import IndeedGraphQLClient
from app.models.company import Company
from app.models.domain import Domain
from app.models.indeed import (
    IndeedCareerSiteReadiness,
    IndeedClientIntegration,
    IndeedCommercialSubscription,
    IndeedEligibilityEvaluation,
    IndeedEmployerMapping,
    IndeedJobMapping,
    IndeedPartnerConfig,
    IndeedSyncCheckpoint,
    IndeedSyncEvent,
)
from app.models.onboarding import CompanyAuthorization
from app.services.audit_service import record_audit_event

ELIGIBILITY_POLICY_VERSION = "2026-12.v1"


def get_indeed_adapter(settings: Settings) -> BaseIndeedJobSyncAdapter:
    """Return sandbox/live adapter when credentials are configured, else mock adapter."""
    if settings.INDEED_CLIENT_ID and settings.INDEED_CLIENT_SECRET:
        oauth = IndeedOAuthClient(
            client_id=settings.INDEED_CLIENT_ID,
            client_secret=settings.INDEED_CLIENT_SECRET,
            token_url=settings.INDEED_OAUTH_TOKEN_URL,
        )
        gql = IndeedGraphQLClient(
            oauth_client=oauth,
            graphql_url=settings.INDEED_GRAPHQL_URL,
        )
        return IndeedJobSyncAdapter(
            graphql_client=gql,
            environment=settings.INDEED_ENVIRONMENT,
            production_publishing_enabled=False,
        )
    return MockIndeedJobSyncAdapter()


class IndeedService:
    """Orchestrates Indeed partner config, mappings, eligibility, opt-out, and sync foundation."""

    async def get_or_create_partner_config(
        self, db: AsyncSession, settings: Settings
    ) -> IndeedPartnerConfig:
        cfg = (
            await db.execute(
                select(IndeedPartnerConfig).where(
                    IndeedPartnerConfig.integration_name == "indeed_job_sync"
                )
            )
        ).scalar_one_or_none()
        if cfg is None:
            cfg = IndeedPartnerConfig(
                integration_name="indeed_job_sync",
                environment=settings.INDEED_ENVIRONMENT,
                partner_status="NOT_CONFIGURED",
                application_status="NOT_CONFIGURED",
                developer_agreement_status="NOT_REQUESTED",
                job_sync_service_status="NOT_REQUESTED",
                indeed_apply_status="NOT_REQUESTED",
                api_base_url=settings.INDEED_GRAPHQL_URL,
                enabled=False,
                production_publishing_enabled=False,
            )
            db.add(cfg)
            await db.commit()
            await db.refresh(cfg)
        return cfg

    async def run_partner_health_check(
        self,
        db: AsyncSession,
        *,
        settings: Settings,
        actor_user_id: uuid.UUID,
        adapter: BaseIndeedJobSyncAdapter | None = None,
    ) -> dict[str, object]:
        cfg = await self.get_or_create_partner_config(db, settings)
        resolved = adapter or get_indeed_adapter(settings)
        result = await resolved.health_check()
        cfg.last_health_check_at = datetime.now(UTC)
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.partner.health_check",
            resource_type="indeed_partner_config",
            resource_id=str(cfg.id),
            metadata={"environment": cfg.environment, "healthy": result.get("healthy", False)},
        )
        await db.commit()
        return {
            "partner_config_id": str(cfg.id),
            "environment": cfg.environment,
            "production_publishing_enabled": False,
            **result,
        }

    async def create_or_update_employer_mapping(
        self,
        db: AsyncSession,
        *,
        company: Company,
        indeed_employer_id: str,
        employer_display_name: str,
        employer_type: str,
        mapping_source: str,
        approve: bool,
        actor_user_id: uuid.UUID,
    ) -> IndeedEmployerMapping:
        clean_eid = indeed_employer_id.strip()
        existing_eid = (
            await db.execute(
                select(IndeedEmployerMapping).where(
                    IndeedEmployerMapping.indeed_employer_id == clean_eid
                )
            )
        ).scalar_one_or_none()
        if existing_eid is not None and existing_eid.company_id != company.id:
            raise AppException(
                "This Indeed employer ID is already mapped to another company",
                status_code=status.HTTP_409_CONFLICT,
            )

        now = datetime.now(UTC)
        if existing_eid is not None:
            existing_eid.employer_display_name = employer_display_name.strip()
            existing_eid.employer_type = employer_type
            existing_eid.mapping_source = mapping_source
            if approve:
                existing_eid.mapping_status = "MAPPED"
                existing_eid.approved_by = actor_user_id
                existing_eid.approved_at = now
            mapping = existing_eid
        else:
            mapping = IndeedEmployerMapping(
                company_id=company.id,
                internal_employer_reference=str(company.id),
                indeed_employer_id=clean_eid,
                employer_display_name=employer_display_name.strip(),
                employer_type=employer_type,
                mapping_status="MAPPED" if approve else "PENDING",
                mapping_source=mapping_source,
                approved_by=actor_user_id if approve else None,
                approved_at=now if approve else None,
            )
            db.add(mapping)
            await db.flush()

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.employer_mapping.saved",
            resource_type="indeed_employer_mapping",
            resource_id=str(mapping.id),
            metadata={"company_id": str(company.id), "status": mapping.mapping_status},
        )
        await db.commit()
        await db.refresh(mapping)
        return mapping

    async def set_commercial_subscription(
        self,
        db: AsyncSession,
        *,
        company: Company,
        subscription_status: str,
        source_system: str,
        source_reference: str | None,
        actor_user_id: uuid.UUID,
    ) -> IndeedCommercialSubscription:
        sub = (
            await db.execute(
                select(IndeedCommercialSubscription).where(
                    IndeedCommercialSubscription.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if sub is None:
            sub = IndeedCommercialSubscription(
                company_id=company.id,
                subscription_status=subscription_status,
                source_system=source_system,
                source_reference=source_reference,
                verified_at=now,
            )
            db.add(sub)
        else:
            sub.subscription_status = subscription_status
            sub.source_system = source_system
            sub.source_reference = source_reference
            sub.verified_at = now

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.subscription.updated",
            resource_type="indeed_commercial_subscription",
            resource_id=str(company.id),
            metadata={"status": subscription_status, "source": source_system},
        )
        await db.commit()
        await db.refresh(sub)
        return sub

    async def update_career_site_readiness(
        self,
        db: AsyncSession,
        *,
        company: Company,
        career_site_url: str,
        domain_id: uuid.UUID | None,
        publicly_accessible: bool,
        is_job_source_of_truth: bool,
        actor_user_id: uuid.UUID,
    ) -> IndeedCareerSiteReadiness:
        ownership_verified = False
        errors: list[str] = []

        if domain_id is not None:
            domain = (
                await db.execute(
                    select(Domain).where(Domain.id == domain_id, Domain.company_id == company.id)
                )
            ).scalar_one_or_none()
            if domain is None:
                raise AppException(
                    "Domain does not belong to this company", status_code=status.HTTP_404_NOT_FOUND
                )
            ownership_verified = domain.ownership_verification_status == "VERIFIED"
            if not ownership_verified:
                errors.append("Domain ownership is not verified")
        else:
            errors.append("No verified company domain linked")

        if not publicly_accessible:
            errors.append("Career site URL is not confirmed publicly accessible")
        if not is_job_source_of_truth:
            errors.append("Platform is not designated as the job source of truth")

        ready = ownership_verified and publicly_accessible and is_job_source_of_truth
        now = datetime.now(UTC)
        rec = (
            await db.execute(
                select(IndeedCareerSiteReadiness).where(
                    IndeedCareerSiteReadiness.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if rec is None:
            rec = IndeedCareerSiteReadiness(
                company_id=company.id,
                domain_id=domain_id,
                career_site_url=career_site_url.strip(),
                career_site_status="READY" if ready else "FAILED",
                ownership_verified=ownership_verified,
                publicly_accessible=publicly_accessible,
                is_job_source_of_truth=is_job_source_of_truth,
                last_checked_at=now,
                last_validated_at=now if ready else None,
                validation_errors=errors,
            )
            db.add(rec)
        else:
            rec.domain_id = domain_id
            rec.career_site_url = career_site_url.strip()
            rec.career_site_status = "READY" if ready else "FAILED"
            rec.ownership_verified = ownership_verified
            rec.publicly_accessible = publicly_accessible
            rec.is_job_source_of_truth = is_job_source_of_truth
            rec.last_checked_at = now
            if ready:
                rec.last_validated_at = now
            rec.validation_errors = errors

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.career_site.validated",
            resource_type="indeed_career_site_readiness",
            resource_id=str(company.id),
            metadata={"status": rec.career_site_status},
        )
        await db.commit()
        await db.refresh(rec)
        return rec

    async def evaluate_eligibility(
        self,
        db: AsyncSession,
        *,
        company: Company,
        settings: Settings,
        actor_user_id: uuid.UUID,
    ) -> IndeedEligibilityEvaluation:
        failed: list[str] = []
        warnings: list[str] = []
        missing: list[str] = []

        if company.lifecycle_status in {"SUSPENDED", "OPTED_OUT"}:
            failed.append(f"company_lifecycle_blocked:{company.lifecycle_status}")
        if company.lifecycle_status not in {"VERIFIED", "AUTHORIZED", "ONBOARDED", "ACTIVE_PAID_CLIENT"}:
            failed.append("company_not_verified")
        if company.lifecycle_status not in {"ONBOARDED", "ACTIVE_PAID_CLIENT"}:
            missing.append("company_onboarding_incomplete")

        # Check active authorization & INDEED_DATA_SHARING scope
        auths = (
            await db.execute(
                select(CompanyAuthorization).where(
                    CompanyAuthorization.company_id == company.id,
                    CompanyAuthorization.authorization_status == "APPROVED",
                    CompanyAuthorization.revoked_at.is_(None),
                )
            )
        ).scalars().all()
        has_indeed_scope = any(
            s.scope_code == "INDEED_DATA_SHARING" and s.is_granted and s.revoked_at is None
            for a in auths
            for s in a.scopes
        )
        if not has_indeed_scope:
            failed.append("missing_indeed_data_sharing_authorization")

        # Check commercial subscription
        sub = (
            await db.execute(
                select(IndeedCommercialSubscription).where(
                    IndeedCommercialSubscription.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if sub is None or sub.subscription_status != "ACTIVE_PAID":
            failed.append("inactive_commercial_subscription")

        # Check Indeed employer mapping
        mapping = (
            await db.execute(
                select(IndeedEmployerMapping).where(
                    IndeedEmployerMapping.company_id == company.id,
                    IndeedEmployerMapping.mapping_status == "MAPPED",
                )
            )
        ).scalar_one_or_none()
        if mapping is None:
            missing.append("missing_indeed_employer_mapping")

        # Check career-site readiness
        career_site = (
            await db.execute(
                select(IndeedCareerSiteReadiness).where(
                    IndeedCareerSiteReadiness.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if career_site is None or career_site.career_site_status != "READY":
            missing.append("career_site_not_ready")

        # Check client opt-out status
        client_int = (
            await db.execute(
                select(IndeedClientIntegration).where(
                    IndeedClientIntegration.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if client_int is not None and client_int.integration_status in {
            "OPT_OUT_REQUESTED",
            "DISCONNECTING",
            "DISABLED",
            "SUSPENDED",
        }:
            failed.append(f"client_integration_{client_int.integration_status.lower()}")

        # Check global partner config
        partner_cfg = await self.get_or_create_partner_config(db, settings)
        if partner_cfg.job_sync_service_status != "APPROVED":
            warnings.append("indeed_job_sync_partner_not_yet_approved")

        if failed:
            outcome = "INELIGIBLE"
        elif missing or warnings:
            outcome = "REQUIRES_REVIEW" if not missing else "INELIGIBLE"
        else:
            outcome = "ELIGIBLE"

        evaluation = IndeedEligibilityEvaluation(
            company_id=company.id,
            policy_version=ELIGIBILITY_POLICY_VERSION,
            outcome=outcome,
            failed_checks=failed,
            warnings=warnings,
            missing_requirements=missing,
            evaluated_by=actor_user_id,
        )
        db.add(evaluation)
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.eligibility.evaluated",
            resource_type="indeed_eligibility_evaluation",
            resource_id=str(company.id),
            metadata={"outcome": outcome, "failed_count": len(failed)},
        )
        await db.commit()
        await db.refresh(evaluation)
        return evaluation

    async def request_client_integration(
        self,
        db: AsyncSession,
        *,
        company: Company,
        settings: Settings,
        actor_user_id: uuid.UUID,
    ) -> IndeedClientIntegration:
        existing = (
            await db.execute(
                select(IndeedClientIntegration).where(
                    IndeedClientIntegration.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if existing is not None and existing.integration_status in {"OPT_OUT_REQUESTED", "DISABLED"}:
            raise AppException(
                "Opted-out client cannot be silently reactivated; new authorization required",
                status_code=status.HTTP_409_CONFLICT,
            )

        evaluation = await self.evaluate_eligibility(
            db, company=company, settings=settings, actor_user_id=actor_user_id
        )
        new_status = "ELIGIBLE" if evaluation.outcome == "ELIGIBLE" else "ELIGIBILITY_REVIEW"

        if existing is None:
            existing = IndeedClientIntegration(
                company_id=company.id,
                integration_status=new_status,
            )
            db.add(existing)
        else:
            existing.integration_status = new_status

        await db.commit()
        await db.refresh(existing)
        return existing

    async def opt_out_client(
        self,
        db: AsyncSession,
        *,
        company: Company,
        reason: str,
        actor_user_id: uuid.UUID,
    ) -> IndeedClientIntegration:
        now = datetime.now(UTC)
        client_int = (
            await db.execute(
                select(IndeedClientIntegration).where(
                    IndeedClientIntegration.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if client_int is None:
            client_int = IndeedClientIntegration(
                company_id=company.id,
                integration_status="OPT_OUT_REQUESTED",
                opt_out_requested_at=now,
                opt_out_reason=reason.strip(),
            )
            db.add(client_int)
        else:
            client_int.integration_status = "OPT_OUT_REQUESTED"
            client_int.opt_out_requested_at = now
            client_int.opt_out_reason = reason.strip()

        # Cancel pending sync events immediately
        await db.execute(
            update(IndeedSyncEvent)
            .where(
                IndeedSyncEvent.company_id == company.id,
                IndeedSyncEvent.event_status == "PENDING",
            )
            .values(event_status="CANCELLED", completed_at=now)
        )

        # Mark any tracked jobs for expiry reconciliation
        mappings = (
            await db.execute(
                select(IndeedJobMapping).where(
                    IndeedJobMapping.company_id == company.id,
                    IndeedJobMapping.job_sync_status.in_(["SUBMITTED", "ACCEPTED", "LIVE"]),
                )
            )
        ).scalars().all()
        for jm in mappings:
            jm.job_sync_status = "REQUIRES_RECONCILIATION"

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.client.opt_out_requested",
            resource_type="indeed_client_integration",
            resource_id=str(company.id),
            metadata={"reason": reason.strip(), "jobs_to_expire": len(mappings)},
        )
        await db.commit()
        await db.refresh(client_int)
        return client_int

    async def disable_client_integration(
        self,
        db: AsyncSession,
        *,
        company: Company,
        actor_user_id: uuid.UUID,
    ) -> IndeedClientIntegration:
        client_int = (
            await db.execute(
                select(IndeedClientIntegration).where(
                    IndeedClientIntegration.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if client_int is None:
            raise AppException("Client integration not found", status_code=status.HTTP_404_NOT_FOUND)

        now = datetime.now(UTC)
        client_int.integration_status = "DISABLED"
        client_int.disabled_at = now

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.client.disabled",
            resource_type="indeed_client_integration",
            resource_id=str(company.id),
        )
        await db.commit()
        await db.refresh(client_int)
        return client_int

    async def reconcile_company_sync(
        self,
        db: AsyncSession,
        *,
        company: Company,
        actor_user_id: uuid.UUID,
    ) -> IndeedSyncEvent:
        client_int = (
            await db.execute(
                select(IndeedClientIntegration).where(
                    IndeedClientIntegration.company_id == company.id
                )
            )
        ).scalar_one_or_none()
        if client_int is None:
            client_int = IndeedClientIntegration(
                company_id=company.id, integration_status="PENDING"
            )
            db.add(client_int)
            await db.flush()

        now = datetime.now(UTC)
        checkpoint = (
            await db.execute(
                select(IndeedSyncCheckpoint).where(
                    IndeedSyncCheckpoint.company_id == company.id,
                    IndeedSyncCheckpoint.checkpoint_type == "RECONCILIATION",
                )
            )
        ).scalar_one_or_none()
        if checkpoint is None:
            checkpoint = IndeedSyncCheckpoint(
                company_id=company.id,
                integration_id=client_int.id,
                checkpoint_type="RECONCILIATION",
                last_attempt_at=now,
                last_successful_sync_at=now,
            )
            db.add(checkpoint)
        else:
            checkpoint.last_attempt_at = now
            checkpoint.last_successful_sync_at = now

        event = IndeedSyncEvent(
            company_id=company.id,
            event_type="RECONCILIATION",
            event_status="COMPLETED",
            idempotency_key=f"reconcile_{company.id}_{uuid.uuid4().hex[:10]}",
            completed_at=now,
        )
        db.add(event)
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="indeed.sync.reconciled",
            resource_type="indeed_sync_event",
            resource_id=event.idempotency_key,
            metadata={"company_id": str(company.id)},
        )
        await db.commit()
        await db.refresh(event)
        return event


indeed_service = IndeedService()
