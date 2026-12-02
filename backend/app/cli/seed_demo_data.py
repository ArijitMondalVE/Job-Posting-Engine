"""Idempotent CLI to seed realistic mock demo data across all platform workflows."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password, hash_token
from app.database.session import AsyncSessionLocal
from app.integrations.registries.registry_factory import seed_registry_sources
from app.models.analytics import SystemAlert
from app.models.company import Company, RegistrySource
from app.models.domain import Domain, DomainOwnershipVerification
from app.models.indeed import (
    IndeedCareerSiteReadiness,
    IndeedCommercialSubscription,
    IndeedEmployerMapping,
)
from app.models.job_generation import Job, JobGenerationVersion
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyRepresentative,
    CompanyVerification,
)
from app.models.orchestration import WorkflowDefinition
from app.models.publishing import JobApproval, JobPublishingRequest
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.services.rbac_seed import seed_roles_and_permissions


async def _ensure_user(
    db: AsyncSession, *, email: str, full_name: str, password: str, role_name: str
) -> User:
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
            is_active=True,
            is_verified=True,
            is_superuser=False,
        )
        db.add(user)
        await db.flush()
    role = (await db.execute(select(Role).where(Role.name == role_name))).scalar_one()
    link = (
        await db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        )
    ).scalar_one_or_none()
    if link is None:
        db.add(UserRole(user_id=user.id, role_id=role.id))
        await db.flush()
    return user


async def seed_demo_data() -> None:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        await seed_roles_and_permissions(db)
        await seed_registry_sources(db, settings)

        job_mgr = await _ensure_user(
            db,
            email="demo-job-manager@example.com",
            full_name="Demo Job Manager",
            password="DemoPass123!",
            role_name="JOB_MANAGER",
        )
        ops_mgr = await _ensure_user(
            db,
            email="demo-ops-manager@example.com",
            full_name="Demo Operations Manager",
            password="DemoPass123!",
            role_name="OPERATIONS_MANAGER",
        )

        reg = (await db.execute(select(RegistrySource).limit(1))).scalar_one()

        # 1. Companies
        apex = (
            await db.execute(
                select(Company).where(Company.registration_number == "DEMO-APEX-001")
            )
        ).scalar_one_or_none()
        if apex is None:
            apex = Company(
                legal_name="Apex FinTech Solutions Ltd",
                registration_number="DEMO-APEX-001",
                country_code="GB",
                company_status="active",
                source_id=reg.id,
                source_reference="DEMO-APEX-001",
                lifecycle_status="ACTIVE_PAID_CLIENT",
                industry_description="Financial Technology",
                website="https://apexfintech-demo.example",
                registered_address="100 Bishopsgate, London, EC2N 4AG",
            )
            db.add(apex)
            await db.flush()

        northstar = (
            await db.execute(
                select(Company).where(Company.registration_number == "DEMO-NORTH-002")
            )
        ).scalar_one_or_none()
        if northstar is None:
            northstar = Company(
                legal_name="Northstar Cloud Systems Ltd",
                registration_number="DEMO-NORTH-002",
                country_code="GB",
                company_status="active",
                source_id=reg.id,
                source_reference="DEMO-NORTH-002",
                lifecycle_status="ONBOARDING_IN_PROGRESS",
                industry_description="Cloud Infrastructure",
                website="https://northstarcloud-demo.example",
                registered_address="22 Station Road, Cambridge, CB1 2JD",
            )
            db.add(northstar)
            await db.flush()

        # 2. Verification
        verif = (
            await db.execute(
                select(CompanyVerification).where(
                    CompanyVerification.verification_reference == "DEMO-VER-APEX-001"
                )
            )
        ).scalar_one_or_none()
        if verif is None:
            db.add(
                CompanyVerification(
                    company_id=apex.id,
                    verification_reference="DEMO-VER-APEX-001",
                    verification_status="VERIFIED",
                    verification_type="OFFICIAL_REGISTRY",
                    registry_source_id=reg.id,
                    registration_number_checked="DEMO-APEX-001",
                    legal_name_checked=apex.legal_name,
                    company_status_checked="active",
                    registered_address_checked=apex.registered_address,
                    verification_method="COMPANIES_HOUSE_MOCK",
                    reviewed_by=ops_mgr.id,
                    reviewed_at=datetime.now(UTC),
                )
            )

        # 3. Domains
        dom_apex = (
            await db.execute(
                select(Domain).where(Domain.normalized_domain_name == "apexfintech-demo.example")
            )
        ).scalar_one_or_none()
        if dom_apex is None:
            dom_apex = Domain(
                company_id=apex.id,
                domain_name="apexfintech-demo.example",
                normalized_domain_name="apexfintech-demo.example",
                dns_provider="mock",
                domain_status="VERIFIED",
                ownership_verification_status="VERIFIED",
                management_status="MANAGED",
                last_dns_checked_at=datetime.now(UTC),
            )
            db.add(dom_apex)
            await db.flush()
            db.add(
                DomainOwnershipVerification(
                    domain_id=dom_apex.id,
                    verification_method="DNS_TXT",
                    challenge_token_hash=hash_token("demo-apex-txt-challenge"),
                    challenge_value="job-engine-verify=demo-apex-001",
                    verification_status="VERIFIED",
                    expires_at=datetime.now(UTC) + timedelta(days=30),
                    verified_at=datetime.now(UTC),
                )
            )

        # 4. Authorization, Subscription, Career Site & Indeed Employer Mapping
        rep = (
            await db.execute(
                select(CompanyRepresentative).where(
                    CompanyRepresentative.company_id == apex.id,
                    CompanyRepresentative.business_email == "rep@apexfintech-demo.example",
                )
            )
        ).scalar_one_or_none()
        if rep is None:
            rep = CompanyRepresentative(
                company_id=apex.id,
                full_name="Alice Sterling",
                business_email="rep@apexfintech-demo.example",
                job_title="Head of Talent",
                representative_type="DIRECTOR",
                identity_verification_status="VERIFIED",
                authority_verification_status="VERIFIED",
                reviewed_by=ops_mgr.id,
                reviewed_at=datetime.now(UTC),
            )
            db.add(rep)
            await db.flush()

        auth = (
            await db.execute(
                select(CompanyAuthorization).where(
                    CompanyAuthorization.authorization_reference == "DEMO-AUTH-APEX-001"
                )
            )
        ).scalar_one_or_none()
        if auth is None:
            auth = CompanyAuthorization(
                company_id=apex.id,
                representative_id=rep.id,
                authorization_reference="DEMO-AUTH-APEX-001",
                authorization_status="APPROVED",
                authorization_version="2026-12.v1",
                authorization_method="PORTAL_SUBMISSION",
                reviewed_by=ops_mgr.id,
                reviewed_at=datetime.now(UTC),
                authorized_at=datetime.now(UTC),
            )
            db.add(auth)
            await db.flush()
            db.add(
                AuthorizationScope(
                    authorization_id=auth.id,
                    scope_code="INDEED_DATA_SHARING",
                    is_granted=True,
                    granted_at=datetime.now(UTC),
                )
            )

        sub = (
            await db.execute(
                select(IndeedCommercialSubscription).where(
                    IndeedCommercialSubscription.company_id == apex.id
                )
            )
        ).scalar_one_or_none()
        if sub is None:
            db.add(
                IndeedCommercialSubscription(
                    company_id=apex.id,
                    subscription_status="ACTIVE_PAID",
                    source_system="DEMO_BILLING",
                    source_reference="DEMO-SUB-APEX-001",
                    verified_at=datetime.now(UTC),
                )
            )

        career_site = (
            await db.execute(
                select(IndeedCareerSiteReadiness).where(
                    IndeedCareerSiteReadiness.company_id == apex.id
                )
            )
        ).scalar_one_or_none()
        if career_site is None:
            db.add(
                IndeedCareerSiteReadiness(
                    company_id=apex.id,
                    domain_id=dom_apex.id,
                    career_site_url="https://apexfintech-demo.example/careers",
                    career_site_status="READY",
                    ownership_verified=True,
                    publicly_accessible=True,
                    is_job_source_of_truth=True,
                    last_checked_at=datetime.now(UTC),
                    last_validated_at=datetime.now(UTC),
                )
            )

        emp_map = (
            await db.execute(
                select(IndeedEmployerMapping).where(
                    IndeedEmployerMapping.indeed_employer_id == "MOCK-EMP-APEX-01"
                )
            )
        ).scalar_one_or_none()
        if emp_map is None:
            db.add(
                IndeedEmployerMapping(
                    company_id=apex.id,
                    internal_employer_reference="APEX-001",
                    indeed_employer_id="MOCK-EMP-APEX-01",
                    employer_display_name=apex.legal_name,
                    employer_type="DIRECT_EMPLOYER",
                    mapping_status="MAPPED",
                    mapping_source="DEMO_SEED",
                    approved_by=ops_mgr.id,
                )
            )
        elif emp_map.mapping_status != "MAPPED":
            emp_map.mapping_status = "MAPPED"

        # 5. Jobs across full lifecycle
        # 5a. Published Job
        job_pub = (
            await db.execute(
                select(Job).where(
                    Job.company_id == apex.id,
                    Job.normalized_title == "senior python backend engineer",
                )
            )
        ).scalar_one_or_none()
        if job_pub is None:
            job_pub = Job(
                company_id=apex.id,
                title="Senior Python Backend Engineer",
                normalized_title="senior python backend engineer",
                structured_data={
                    "title": "Senior Python Backend Engineer",
                    "summary": "Build resilient FastAPI microservices and PostgreSQL data pipelines for Apex FinTech Solutions.",
                    "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
                },
                employment_type="FULL_TIME",
                work_arrangement="HYBRID",
                location="London, UK",
                status="PUBLISHED",
                current_version_number=1,
                created_by=job_mgr.id,
            )
            db.add(job_pub)
            await db.flush()
            ver_pub = JobGenerationVersion(
                job_id=job_pub.id,
                version_number=1,
                structured_output=job_pub.structured_data,
                provenance_metadata={"source": "demo_seed", "verified_policy": True},
                provider_metadata={"provider": "mock", "model": "demo-template"},
                validation_result={"is_valid": True, "warnings": []},
                quality_score=92,
                created_by=job_mgr.id,
            )
            db.add(ver_pub)
            await db.flush()
            appr_pub = JobApproval(
                job_id=job_pub.id,
                job_version_id=ver_pub.id,
                company_id=apex.id,
                submitted_by=job_mgr.id,
                reviewed_by=ops_mgr.id,
                approval_status="APPROVED",
                submission_note="Ready for Q4 engineering hiring.",
                reviewer_comment="Approved after separation-of-duties review.",
                quality_score_snapshot=92,
                reviewed_at=datetime.now(UTC),
            )
            db.add(appr_pub)
            await db.flush()
            db.add(
                JobPublishingRequest(
                    job_id=job_pub.id,
                    job_version_id=ver_pub.id,
                    company_id=apex.id,
                    approval_id=appr_pub.id,
                    requested_by=job_mgr.id,
                    provider="mock",
                    environment="mock",
                    operation="PUBLISH",
                    request_status="PUBLISHED",
                    idempotency_key="demo-pub-apex-python-001",
                    attempt_count=1,
                    provider_reference="MOCK-REF-001",
                    sourced_posting_id="MOCK-INDEED-APEX-001",
                    confirmed_by_user=True,
                    completed_at=datetime.now(UTC),
                )
            )

        # 5b. Unknown-status Job (demonstrates Reconciliation)
        job_unk = (
            await db.execute(
                select(Job).where(
                    Job.company_id == apex.id,
                    Job.normalized_title == "lead cloud devops architect",
                )
            )
        ).scalar_one_or_none()
        if job_unk is None:
            job_unk = Job(
                company_id=apex.id,
                title="Lead Cloud DevOps Architect",
                normalized_title="lead cloud devops architect",
                structured_data={
                    "title": "Lead Cloud DevOps Architect",
                    "summary": "Own Kubernetes, Terraform, and CI/CD reliability across multi-region deployments.",
                    "skills": ["Kubernetes", "Terraform", "AWS", "CI/CD"],
                },
                employment_type="FULL_TIME",
                work_arrangement="REMOTE",
                location="Remote (UK)",
                status="APPROVED",
                current_version_number=1,
                created_by=job_mgr.id,
            )
            db.add(job_unk)
            await db.flush()
            ver_unk = JobGenerationVersion(
                job_id=job_unk.id,
                version_number=1,
                structured_output=job_unk.structured_data,
                provenance_metadata={"source": "demo_seed", "verified_policy": True},
                provider_metadata={"provider": "mock", "model": "demo-template"},
                validation_result={"is_valid": True, "warnings": []},
                quality_score=88,
                created_by=job_mgr.id,
            )
            db.add(ver_unk)
            await db.flush()
            appr_unk = JobApproval(
                job_id=job_unk.id,
                job_version_id=ver_unk.id,
                company_id=apex.id,
                submitted_by=job_mgr.id,
                reviewed_by=ops_mgr.id,
                approval_status="APPROVED",
                submission_note="Remote eligibility verified.",
                reviewer_comment="Approved for publishing.",
                quality_score_snapshot=88,
                reviewed_at=datetime.now(UTC),
            )
            db.add(appr_unk)
            await db.flush()
            db.add(
                JobPublishingRequest(
                    job_id=job_unk.id,
                    job_version_id=ver_unk.id,
                    company_id=apex.id,
                    approval_id=appr_unk.id,
                    requested_by=job_mgr.id,
                    provider="mock",
                    environment="mock",
                    operation="PUBLISH",
                    request_status="PUBLISH_STATUS_UNKNOWN",
                    idempotency_key="demo-pub-apex-devops-002",
                    attempt_count=1,
                    error_message_safe="Simulated timeout awaiting reconciliation.",
                    confirmed_by_user=True,
                )
            )

        # 5c. Pending Approval Job (demonstrates /approvals)
        job_pend = (
            await db.execute(
                select(Job).where(
                    Job.company_id == apex.id,
                    Job.normalized_title == "product ux designer",
                )
            )
        ).scalar_one_or_none()
        if job_pend is None:
            job_pend = Job(
                company_id=apex.id,
                title="Product UX Designer",
                normalized_title="product ux designer",
                structured_data={
                    "title": "Product UX Designer",
                    "summary": "Design intuitive enterprise workflows and accessible SaaS interfaces.",
                    "skills": ["Figma", "Design Systems", "User Research"],
                },
                employment_type="FULL_TIME",
                work_arrangement="HYBRID",
                location="London, UK",
                status="PENDING_APPROVAL",
                current_version_number=1,
                created_by=job_mgr.id,
            )
            db.add(job_pend)
            await db.flush()
            ver_pend = JobGenerationVersion(
                job_id=job_pend.id,
                version_number=1,
                structured_output=job_pend.structured_data,
                provenance_metadata={"source": "demo_seed"},
                provider_metadata={"provider": "mock", "model": "demo-template"},
                validation_result={"is_valid": True, "warnings": []},
                quality_score=85,
                created_by=job_mgr.id,
            )
            db.add(ver_pend)
            await db.flush()
            db.add(
                JobApproval(
                    job_id=job_pend.id,
                    job_version_id=ver_pend.id,
                    company_id=apex.id,
                    submitted_by=job_mgr.id,
                    approval_status="PENDING_APPROVAL",
                    submission_note="Ready for independent human review.",
                    quality_score_snapshot=85,
                )
            )
        else:
            existing_versions = (
                await db.execute(
                    select(JobGenerationVersion).where(
                        JobGenerationVersion.job_id.in_([job_pub.id, job_unk.id, job_pend.id])
                    )
                )
            ).scalars().all()
            for v in existing_versions:
                if (v.validation_result or {}).get("is_valid") is not True:
                    v.validation_result = {"is_valid": True, "warnings": []}

        # 6. Automation Workflow Definition
        wf = (
            await db.execute(
                select(WorkflowDefinition).where(
                    WorkflowDefinition.slug == "demo-company-job-pipeline"
                )
            )
        ).scalar_one_or_none()
        if wf is None:
            db.add(
                WorkflowDefinition(
                    name="Company Onboarding & Job Publishing Pipeline",
                    slug="demo-company-job-pipeline",
                    description="End-to-end demo workflow with human approval checkpoint.",
                    workflow_type="JOB_PUBLISHING",
                    version=1,
                    status="ACTIVE",
                    trigger_type="MANUAL",
                    configuration={"environment": "demo"},
                    created_by=ops_mgr.id,
                )
            )

        # 7. Operational Alert
        alert = (
            await db.execute(
                select(SystemAlert).where(
                    SystemAlert.fingerprint == "demo-publishing-reconciliation-needed"
                )
            )
        ).scalar_one_or_none()
        if alert is None:
            db.add(
                SystemAlert(
                    fingerprint="demo-publishing-reconciliation-needed",
                    alert_type="PUBLISHING_UNKNOWN_OUTCOME",
                    severity="MEDIUM",
                    status="OPEN",
                    title="Publishing Request Requires Reconciliation",
                    description="Lead Cloud DevOps Architect returned PUBLISH_STATUS_UNKNOWN in mock mode and awaits reconciliation.",
                    company_id=apex.id,
                    source_type="publishing_request",
                    occurrence_count=1,
                )
            )

        await db.commit()
        print("DEMO_SEED_OK")


if __name__ == "__main__":
    asyncio.run(seed_demo_data())
