"""Company context retrieval for grounded AI job generation."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.ai.schemas import AICompanyContext
from app.models.company import Company
from app.models.domain import Domain


async def get_company_context(db: AsyncSession, company_id: uuid.UUID) -> AICompanyContext:
    """Load verified company and domain metadata for prompt grounding."""
    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise ValueError(f"Company {company_id} not found.")

    domains = (
        await db.execute(
            select(Domain)
            .where(Domain.company_id == company_id)
            .order_by(Domain.created_at.asc())
        )
    ).scalars().all()

    verified_domain = next(
        (
            d.domain_name
            for d in domains
            if d.ownership_verification_status == "VERIFIED" or d.domain_status == "ACTIVE"
        ),
        domains[0].domain_name if domains else None,
    )

    company_name = (company.trading_name or company.legal_name).strip()
    allowed_facts = {
        "legal_name": company.legal_name,
        "trading_name": company.trading_name,
        "country_code": company.country_code,
        "city": company.city,
        "region": company.region,
        "country": company.country,
        "industry_description": company.industry_description,
        "website": company.website,
        "verified_domain": verified_domain,
        "company_status": company.company_status,
        "lifecycle_status": company.lifecycle_status,
    }

    return AICompanyContext(
        company_id=str(company.id),
        company_name=company_name,
        verified_domain=verified_domain,
        industry=company.industry_description,
        country=company.country or company.country_code,
        city=company.city,
        state=company.region,
        website_url=company.website,
        description=None,
        allowed_facts={k: v for k, v in allowed_facts.items() if v is not None},
    )
