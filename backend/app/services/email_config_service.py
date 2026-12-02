import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.domains.base import BaseDNSProviderAdapter
from app.integrations.domains.registry import get_dns_adapter, get_email_adapter
from app.integrations.domains.schemas import NormalizedDNSRecord
from app.models.company import Company
from app.models.domain import (
    DNSChangePlan,
    DNSRecord,
    Domain,
    DomainProviderConnection,
    EmailDomainConfiguration,
)
from app.services.audit_service import record_audit_event
from app.services.dns_service import dns_service
from app.services.domain_authz_guard import require_company_domain_scopes


class EmailConfigService:
    """Manages domain-level business email DNS planning and verification."""

    async def configure_email_domain(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        email_provider: str,
        actor_user_id: uuid.UUID,
    ) -> tuple[EmailDomainConfiguration, DNSChangePlan]:
        await require_company_domain_scopes(
            db,
            company=company,
            required_scopes=["BUSINESS_EMAIL_CONFIGURATION", "DNS_CONFIGURATION"],
        )

        email_adapter = get_email_adapter(email_provider)
        info = await email_adapter.create_email_domain(domain.normalized_domain_name)
        required_records = await email_adapter.get_required_dns_records(
            domain.normalized_domain_name
        )

        existing_records = (
            await db.execute(select(DNSRecord).where(DNSRecord.domain_id == domain.id))
        ).scalars().all()

        plan_items: list[dict] = []
        for req in required_records:
            # Safe SPF merge: never create duplicate SPF records on the same hostname
            if req.record_type == "TXT" and req.record_value.startswith("v=spf1"):
                existing_spf = next(
                    (
                        r
                        for r in existing_records
                        if r.record_type == "TXT"
                        and r.record_name.lower() == req.record_name.lower()
                        and r.record_value.lower().startswith("v=spf1")
                    ),
                    None,
                )
                if existing_spf is not None:
                    if "include:_spf.mailprovider.example.com" not in existing_spf.record_value:
                        merged = existing_spf.record_value.replace(
                            " ~all", " include:_spf.mailprovider.example.com ~all"
                        ).replace(" -all", " include:_spf.mailprovider.example.com -all")
                        plan_items.append(
                            {
                                "operation": "UPDATE",
                                "record_type": "TXT",
                                "record_name": req.record_name,
                                "previous_value": existing_spf.record_value,
                                "proposed_value": merged,
                                "proposed_ttl": req.ttl,
                            }
                        )
                    continue

            plan_items.append(
                {
                    "operation": "CREATE",
                    "record_type": req.record_type,
                    "record_name": req.record_name,
                    "proposed_value": req.record_value,
                    "proposed_ttl": req.ttl,
                    "proposed_priority": req.priority,
                }
            )

        plan = await dns_service.create_change_plan(
            db,
            company=company,
            domain=domain,
            purpose=f"Business email DNS setup ({email_provider})",
            items_payload=plan_items,
            idempotency_key=f"email_{domain.id}_{uuid.uuid4().hex[:8]}",
            actor_user_id=actor_user_id,
        )

        config = EmailDomainConfiguration(
            domain_id=domain.id,
            company_id=company.id,
            email_provider=email_provider,
            configuration_status="PENDING",
            provider_domain_reference=info["provider_domain_reference"],
        )
        db.add(config)
        await db.flush()

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="email.configuration_requested",
            resource_type="email_domain_configuration",
            resource_id=str(config.id),
            metadata={"company_id": str(company.id), "provider": email_provider},
        )
        await db.commit()
        await db.refresh(config)
        return config, plan

    async def verify_email_domain(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        config: EmailDomainConfiguration,
        settings: Settings,
        actor_user_id: uuid.UUID,
        dns_adapter: BaseDNSProviderAdapter | None = None,
    ) -> EmailDomainConfiguration:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["BUSINESS_EMAIL_CONFIGURATION"]
        )

        conn = (
            await db.execute(
                select(DomainProviderConnection)
                .where(
                    DomainProviderConnection.domain_id == domain.id,
                    DomainProviderConnection.provider_type == "DNS",
                    DomainProviderConnection.connection_status == "CONNECTED",
                )
                .limit(1)
            )
        ).scalar_one_or_none()

        records: list[NormalizedDNSRecord]
        if conn is not None and domain.dns_zone_reference:
            adapter = dns_adapter or get_dns_adapter(conn.provider_name, settings)
            records = await adapter.list_records(
                domain.dns_zone_reference, conn.credential_reference
            )
        else:
            rows = (
                await db.execute(select(DNSRecord).where(DNSRecord.domain_id == domain.id))
            ).scalars().all()
            records = [
                NormalizedDNSRecord(
                    provider_record_id=r.provider_record_id,
                    record_type=r.record_type,
                    record_name=r.record_name,
                    record_value=r.record_value,
                    priority=r.priority,
                    ttl=r.ttl,
                )
                for r in rows
            ]

        email_adapter = get_email_adapter(config.email_provider)
        result = await email_adapter.verify_email_domain(domain.normalized_domain_name, records)

        config.mx_verified = result.mx_verified
        config.spf_verified = result.spf_verified
        config.dkim_verified = result.dkim_verified
        config.dmarc_verified = result.dmarc_verified
        config.last_checked_at = datetime.now(UTC)
        config.configuration_status = (
            "ACTIVE"
            if result.verified
            else (
                "PARTIALLY_CONFIGURED"
                if any([result.mx_verified, result.spf_verified, result.dkim_verified, result.dmarc_verified])
                else "PENDING"
            )
        )

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="email.verification_checked",
            resource_type="email_domain_configuration",
            resource_id=str(config.id),
            metadata={"company_id": str(company.id), "status": config.configuration_status},
        )
        await db.commit()
        await db.refresh(config)
        return config


email_config_service = EmailConfigService()
