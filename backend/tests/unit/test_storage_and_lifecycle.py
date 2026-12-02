import uuid
from pathlib import Path

import pytest

from app.core.exceptions import AppException
from app.models.company import Company
from app.services.company_lifecycle_service import (
    ensure_company_not_blocked,
    transition_company_lifecycle,
)
from app.services.storage_service import (
    LocalPrivateStorageAdapter,
    sanitize_filename,
    validate_file_content,
)


def test_sanitize_filename_prevents_traversal() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my cert (1).pdf") == "my_cert__1_.pdf"


def test_validate_file_content_checks_magic_bytes() -> None:
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj"
    digest = validate_file_content(content=pdf_bytes, mime_type="application/pdf")
    assert len(digest) == 64

    with pytest.raises(AppException):
        validate_file_content(content=b"not a pdf", mime_type="application/pdf")


def test_local_storage_and_signed_tokens(tmp_path: Path) -> None:
    storage = LocalPrivateStorageAdapter(base_dir=tmp_path)
    company_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    key = storage.save_file(
        company_id=company_id, filename="proof.pdf", content=b"%PDF-1.4\ncontent"
    )
    assert storage.read_file(key).startswith(b"%PDF-1.4")

    token, expires = storage.generate_signed_token(
        document_id=doc_id, storage_key=key, ttl_seconds=60
    )
    assert storage.verify_signed_token(
        document_id=doc_id, storage_key=key, token=token, expires=expires
    )
    assert not storage.verify_signed_token(
        document_id=doc_id, storage_key=key, token="wrong", expires=expires
    )


async def test_lifecycle_transitions_and_blocking() -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from app.database.base import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        company = Company(
            id=uuid.uuid4(),
            legal_name="Lifecycle Test Ltd",
            registration_number="11223344",
            country_code="GB",
            company_status="active",
            source_id=uuid.uuid4(),
            source_reference="/company/11223344",
            lifecycle_status="DISCOVERED",
        )
        # Cannot skip directly from DISCOVERED to AUTHORIZED
        with pytest.raises(AppException) as exc:
            await transition_company_lifecycle(
                db, company=company, target_status="AUTHORIZED", actor_user_id=None
            )
        assert exc.value.status_code == 409

        await transition_company_lifecycle(
            db,
            company=company,
            target_status="SUSPENDED",
            actor_user_id=None,
            reason="Compliance hold",
        )
        with pytest.raises(AppException) as blocked:
            ensure_company_not_blocked(company)
        assert blocked.value.status_code == 403

    await engine.dispose()
