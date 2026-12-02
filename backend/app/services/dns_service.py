import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppException
from app.integrations.domains.base import BaseDNSProviderAdapter
from app.integrations.domains.registry import get_dns_adapter
from app.integrations.domains.schemas import NormalizedDNSRecord
from app.models.company import Company
from app.models.domain import (
    DNSChangeItem,
    DNSChangePlan,
    DNSRecord,
    Domain,
    DomainProviderConnection,
)
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.auth_service import extract_user_rbac
from app.services.domain_authz_guard import require_company_domain_scopes


def detect_dns_conflicts(records: list[DNSRecord | NormalizedDNSRecord]) -> list[str]:
    """Detect duplicate SPF records and CNAME conflicts."""
    warnings: list[str] = []
    spf_counts: dict[str, int] = {}
    types_by_name: dict[str, set[str]] = {}

    for rec in records:
        name = rec.record_name.lower()
        rtype = rec.record_type.upper()
        types_by_name.setdefault(name, set()).add(rtype)
        if rtype == "TXT" and rec.record_value.lower().startswith("v=spf1"):
            spf_counts[name] = spf_counts.get(name, 0) + 1

    for host, count in spf_counts.items():
        if count > 1:
            warnings.append(f"Multiple SPF records ({count}) detected for {host}")

    for host, types in types_by_name.items():
        if "CNAME" in types and len(types) > 1:
            warnings.append(f"CNAME conflict with {', '.join(sorted(types - {'CNAME'}))} on {host}")

    return warnings


class DNSService:
    """Handles DNS synchronization, change planning, approval, execution, and rollback."""

    async def _get_dns_connection(
        self, db: AsyncSession, domain: Domain
    ) -> DomainProviderConnection:
        conn = (
            await db.execute(
                select(DomainProviderConnection)
                .where(
                    DomainProviderConnection.domain_id == domain.id,
                    DomainProviderConnection.provider_type == "DNS",
                    DomainProviderConnection.connection_status == "CONNECTED",
                )
                .order_by(DomainProviderConnection.connected_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if conn is None or not domain.dns_zone_reference:
            raise AppException(
                "No active DNS provider connection for this domain",
                status_code=status.HTTP_409_CONFLICT,
            )
        return conn

    async def sync_records(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        settings: Settings,
        actor_user_id: uuid.UUID,
        adapter: BaseDNSProviderAdapter | None = None,
    ) -> tuple[list[DNSRecord], list[str]]:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DNS_CONFIGURATION"]
        )
        conn = await self._get_dns_connection(db, domain)
        dns_adapter = adapter or get_dns_adapter(conn.provider_name, settings)
        remote_records = await dns_adapter.list_records(
            domain.dns_zone_reference or "", conn.credential_reference
        )

        now = datetime.now(UTC)
        existing_rows = (
            await db.execute(select(DNSRecord).where(DNSRecord.domain_id == domain.id))
        ).scalars().all()
        existing_by_key = {
            (r.record_type, r.record_name.lower(), r.record_value): r for r in existing_rows
        }

        for remote in remote_records:
            key = (remote.record_type.upper(), remote.record_name.lower(), remote.record_value)
            if key in existing_by_key:
                row = existing_by_key[key]
                row.provider_record_id = remote.provider_record_id
                row.ttl = remote.ttl
                row.priority = remote.priority
                row.last_synced_at = now
            else:
                db.add(
                    DNSRecord(
                        domain_id=domain.id,
                        provider_record_id=remote.provider_record_id,
                        record_type=remote.record_type.upper(),
                        record_name=remote.record_name.lower(),
                        record_value=remote.record_value,
                        priority=remote.priority,
                        ttl=remote.ttl,
                        proxied=remote.proxied,
                        source="PROVIDER_SYNC",
                        managed_by_platform=False,
                        last_synced_at=now,
                    )
                )

        domain.last_dns_checked_at = now
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="dns.snapshot_retrieved",
            resource_type="domain",
            resource_id=str(domain.id),
            metadata={"company_id": str(company.id), "record_count": len(remote_records)},
        )
        await db.commit()

        rows = (
            await db.execute(
                select(DNSRecord)
                .where(DNSRecord.domain_id == domain.id)
                .order_by(DNSRecord.record_type, DNSRecord.record_name)
            )
        ).scalars().all()
        return list(rows), detect_dns_conflicts(list(rows))

    async def create_change_plan(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        purpose: str,
        items_payload: list[dict],
        idempotency_key: str,
        actor_user_id: uuid.UUID,
    ) -> DNSChangePlan:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DNS_CONFIGURATION"]
        )

        existing_plan = (
            await db.execute(
                select(DNSChangePlan).where(DNSChangePlan.idempotency_key == idempotency_key)
            )
        ).scalar_one_or_none()
        if existing_plan is not None:
            return existing_plan

        current_records = (
            await db.execute(select(DNSRecord).where(DNSRecord.domain_id == domain.id))
        ).scalars().all()

        plan_ref = f"DNS-{uuid.uuid4().hex[:10].upper()}"
        rollback_items: list[dict] = []
        plan = DNSChangePlan(
            domain_id=domain.id,
            company_id=company.id,
            plan_reference=plan_ref,
            purpose=purpose.strip(),
            change_status="PENDING_APPROVAL",
            created_by=actor_user_id,
            idempotency_key=idempotency_key,
            rollback_plan={},
        )
        db.add(plan)
        await db.flush()

        for item in items_payload:
            op = item["operation"].upper()
            rtype = item["record_type"].upper()
            rname = item["record_name"].lower().strip()
            match = next(
                (
                    r
                    for r in current_records
                    if r.record_type == rtype and r.record_name.lower() == rname
                ),
                None,
            )
            prev_val = item.get("previous_value") or (match.record_value if match else None)
            prev_ttl = item.get("previous_ttl") or (match.ttl if match else None)
            prev_prio = item.get("previous_priority") or (match.priority if match else None)

            db.add(
                DNSChangeItem(
                    change_plan_id=plan.id,
                    operation=op,
                    record_type=rtype,
                    record_name=rname,
                    previous_value=prev_val,
                    proposed_value=item.get("proposed_value"),
                    previous_ttl=prev_ttl,
                    proposed_ttl=item.get("proposed_ttl", 3600),
                    previous_priority=prev_prio,
                    proposed_priority=item.get("proposed_priority"),
                    item_status="PENDING",
                )
            )
            rollback_items.append(
                {
                    "operation": "DELETE" if op == "CREATE" else ("CREATE" if op == "DELETE" else "UPDATE"),
                    "record_type": rtype,
                    "record_name": rname,
                    "restore_value": prev_val,
                    "restore_ttl": prev_ttl or 3600,
                    "restore_priority": prev_prio,
                }
            )

        plan.rollback_plan = {"items": rollback_items}
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="dns.change_plan_created",
            resource_type="dns_change_plan",
            resource_id=plan_ref,
            metadata={"company_id": str(company.id), "item_count": len(items_payload)},
        )
        await db.commit()
        await db.refresh(plan)
        return plan

    async def approve_change_plan(
        self,
        db: AsyncSession,
        *,
        company: Company,
        plan: DNSChangePlan,
        approver: User,
        confirm_destructive: bool = False,
    ) -> DNSChangePlan:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DNS_CONFIGURATION"]
        )
        if plan.change_status != "PENDING_APPROVAL":
            raise AppException(
                f"Cannot approve plan in status {plan.change_status}",
                status_code=status.HTTP_409_CONFLICT,
            )

        roles, _, _ = extract_user_rbac(approver)
        if (
            plan.created_by == approver.id
            and not (approver.is_superuser or "SUPER_ADMIN" in roles)
        ):
            raise AppException(
                "Separation of duties: creator cannot be the sole approver of a DNS change plan",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        has_delete = any(i.operation == "DELETE" for i in plan.items)
        if has_delete and not confirm_destructive:
            raise AppException(
                "Destructive DNS DELETE items require explicit confirm_destructive=true",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        plan.change_status = "APPROVED"
        plan.approved_by = approver.id
        plan.approved_at = datetime.now(UTC)

        await record_audit_event(
            db,
            actor_user_id=approver.id,
            action="dns.change_plan_approved",
            resource_type="dns_change_plan",
            resource_id=plan.plan_reference,
            metadata={"company_id": str(company.id), "has_destructive": has_delete},
        )
        await db.commit()
        await db.refresh(plan)
        return plan

    async def execute_change_plan(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        plan: DNSChangePlan,
        settings: Settings,
        actor_user_id: uuid.UUID,
        adapter: BaseDNSProviderAdapter | None = None,
    ) -> DNSChangePlan:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DNS_CONFIGURATION"]
        )
        if plan.change_status != "APPROVED":
            raise AppException(
                "DNS change plan must be APPROVED before execution",
                status_code=status.HTTP_409_CONFLICT,
            )

        conn = await self._get_dns_connection(db, domain)
        dns_adapter = adapter or get_dns_adapter(conn.provider_name, settings)
        zone_id = domain.dns_zone_reference or ""

        # Stale-plan detection against live provider state
        current_remote = await dns_adapter.list_records(zone_id, conn.credential_reference)
        for item in plan.items:
            if item.operation in {"UPDATE", "DELETE"} and item.previous_value is not None:
                live = next(
                    (
                        r
                        for r in current_remote
                        if r.record_type == item.record_type
                        and r.record_name.lower() == item.record_name.lower()
                    ),
                    None,
                )
                if live is None or live.record_value != item.previous_value:
                    plan.change_status = "FAILED"
                    plan.failure_summary = (
                        f"Stale plan detected for {item.record_type} {item.record_name}"
                    )
                    await db.commit()
                    raise AppException(plan.failure_summary, status_code=status.HTTP_409_CONFLICT)

        now = datetime.now(UTC)
        plan.change_status = "APPLYING"
        plan.applied_at = now
        await db.flush()

        for item in plan.items:
            if item.operation == "CREATE":
                rec = NormalizedDNSRecord(
                    record_type=item.record_type,
                    record_name=item.record_name,
                    record_value=item.proposed_value or "",
                    ttl=item.proposed_ttl or 3600,
                    priority=item.proposed_priority,
                )
                created = await dns_adapter.create_record(zone_id, rec, conn.credential_reference)
                db.add(
                    DNSRecord(
                        domain_id=domain.id,
                        provider_record_id=created.provider_record_id,
                        record_type=created.record_type,
                        record_name=created.record_name.lower(),
                        record_value=created.record_value,
                        priority=created.priority,
                        ttl=created.ttl,
                        source="PLATFORM_MANAGED",
                        managed_by_platform=True,
                        last_synced_at=now,
                    )
                )
                item.item_status = "APPLIED"
            elif item.operation == "UPDATE":
                live = next(
                    r
                    for r in current_remote
                    if r.record_type == item.record_type
                    and r.record_name.lower() == item.record_name.lower()
                )
                rec = NormalizedDNSRecord(
                    record_type=item.record_type,
                    record_name=item.record_name,
                    record_value=item.proposed_value or "",
                    ttl=item.proposed_ttl or 3600,
                    priority=item.proposed_priority,
                )
                await dns_adapter.update_record(
                    zone_id, live.provider_record_id or "", rec, conn.credential_reference
                )
                item.item_status = "APPLIED"
            elif item.operation == "DELETE":
                live = next(
                    r
                    for r in current_remote
                    if r.record_type == item.record_type
                    and r.record_name.lower() == item.record_name.lower()
                )
                await dns_adapter.delete_record(
                    zone_id, live.provider_record_id or "", conn.credential_reference
                )
                item.item_status = "APPLIED"

        plan.change_status = "COMPLETED"
        plan.completed_at = datetime.now(UTC)
        domain.domain_status = "ACTIVE"

        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="dns.change_plan_executed",
            resource_type="dns_change_plan",
            resource_id=plan.plan_reference,
            metadata={"company_id": str(company.id)},
        )
        await db.commit()
        await db.refresh(plan)
        return plan

    async def rollback_change_plan(
        self,
        db: AsyncSession,
        *,
        company: Company,
        domain: Domain,
        plan: DNSChangePlan,
        settings: Settings,
        actor_user_id: uuid.UUID,
        adapter: BaseDNSProviderAdapter | None = None,
    ) -> DNSChangePlan:
        await require_company_domain_scopes(
            db, company=company, required_scopes=["DNS_CONFIGURATION"]
        )
        if plan.change_status not in {"COMPLETED", "APPLIED", "FAILED"}:
            raise AppException(
                f"Cannot rollback plan in status {plan.change_status}",
                status_code=status.HTTP_409_CONFLICT,
            )

        conn = await self._get_dns_connection(db, domain)
        dns_adapter = adapter or get_dns_adapter(conn.provider_name, settings)
        zone_id = domain.dns_zone_reference or ""
        current_remote = await dns_adapter.list_records(zone_id, conn.credential_reference)

        for rb in plan.rollback_plan.get("items", []):
            op = rb["operation"]
            if op == "DELETE":
                for r in current_remote:
                    if (
                        r.record_type == rb["record_type"]
                        and r.record_name.lower() == rb["record_name"].lower()
                    ):
                        await dns_adapter.delete_record(
                            zone_id, r.provider_record_id or "", conn.credential_reference
                        )
            elif op == "CREATE" and rb.get("restore_value"):
                await dns_adapter.create_record(
                    zone_id,
                    NormalizedDNSRecord(
                        record_type=rb["record_type"],
                        record_name=rb["record_name"],
                        record_value=rb["restore_value"],
                        ttl=rb.get("restore_ttl", 3600),
                        priority=rb.get("restore_priority"),
                    ),
                    conn.credential_reference,
                )

        plan.change_status = "ROLLED_BACK"
        await record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="dns.change_plan_rolled_back",
            resource_type="dns_change_plan",
            resource_id=plan.plan_reference,
            metadata={"company_id": str(company.id)},
        )
        await db.commit()
        await db.refresh(plan)
        return plan


dns_service = DNSService()
