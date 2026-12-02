import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select

from app.database.session import AsyncSessionLocal
from app.models.onboarding import CompanyAuthorization, CompanyDocument
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _expire_records_async() -> dict[str, int]:
    now = datetime.now(UTC)
    expired_docs = 0
    expired_auths = 0
    async with AsyncSessionLocal() as db:
        docs = (
            await db.execute(
                select(CompanyDocument).where(
                    CompanyDocument.expires_at.is_not(None),
                    CompanyDocument.expires_at <= now,
                    CompanyDocument.document_status != "EXPIRED",
                )
            )
        ).scalars().all()
        for doc in docs:
            doc.document_status = "EXPIRED"
            expired_docs += 1

        auths = (
            await db.execute(
                select(CompanyAuthorization).where(
                    CompanyAuthorization.valid_until.is_not(None),
                    CompanyAuthorization.valid_until <= now,
                    CompanyAuthorization.authorization_status == "APPROVED",
                )
            )
        ).scalars().all()
        for auth in auths:
            auth.authorization_status = "EXPIRED"
            for scope in auth.scopes:
                scope.is_granted = False
            expired_auths += 1

        await db.commit()
    logger.info("Expiry check complete: docs=%s auths=%s", expired_docs, expired_auths)
    return {"expired_documents": expired_docs, "expired_authorizations": expired_auths}


@celery_app.task(name="app.workers.onboarding_tasks.check_expiries_task")
def check_expiries_task() -> dict[str, int]:
    """Check and mark expired company documents and authorizations without auto-approving anything."""
    return asyncio.run(_expire_records_async())
