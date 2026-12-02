import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_company_scope,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.audit import AuditLog
from app.models.company import Company
from app.models.onboarding import (
    CompanyAuthorization,
    CompanyConsent,
    CompanyDocument,
    CompanyRepresentative,
    CompanyVerification,
)
from app.models.user import User
from app.schemas.company import CompanySummaryResponse
from app.schemas.onboarding import (
    AuditTimelineItem,
    AuthorizationRequestCreate,
    AuthorizationResponse,
    AuthorizationReviewRequest,
    AuthorizationScopeResponse,
    AuthorizationTemplateResponse,
    CompanyActivateRequest,
    ConsentResponse,
    DocumentAccessUrlResponse,
    DocumentResponse,
    DocumentReviewRequest,
    OnboardingChecklistUpdateRequest,
    OnboardingResponse,
    RepresentativeCreateRequest,
    RepresentativeResponse,
    RepresentativeReviewRequest,
    RepresentativeUpdateRequest,
    RevokeRequest,
    VerificationResponse,
    VerificationReviewRequest,
)
from app.services.company_lifecycle_service import transition_company_lifecycle
from app.services.onboarding_service import (
    AUTHORIZATION_SCOPE_DEFINITIONS,
    AUTHORIZATION_TEMPLATE_VERSION,
    SAMPLE_CONSENT_TEXT,
    onboarding_service,
)
from app.services.storage_service import private_storage
from app.services.verification_service import company_verification_service

router = APIRouter(prefix="/companies/{company_id}", tags=["Company Onboarding"])


async def _get_scoped_company(
    company_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Company:
    enforce_company_scope(user, company_id)
    company = (await db.execute(select(Company).where(Company.id == company_id))).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


def _meta(request: Request) -> tuple[str | None, str | None]:
    return (
        request.client.host if request.client else None,
        request.headers.get("user-agent"),
    )


def _to_auth_response(auth: CompanyAuthorization) -> AuthorizationResponse:
    return AuthorizationResponse(
        id=auth.id,
        company_id=auth.company_id,
        representative_id=auth.representative_id,
        authorization_reference=auth.authorization_reference,
        authorization_status=auth.authorization_status,
        authorization_version=auth.authorization_version,
        authorization_method=auth.authorization_method,
        review_notes=auth.review_notes,
        reviewed_by=auth.reviewed_by,
        reviewed_at=auth.reviewed_at,
        authorized_at=auth.authorized_at,
        revoked_at=auth.revoked_at,
        revocation_reason=auth.revocation_reason,
        scopes=[
            AuthorizationScopeResponse(
                id=s.id,
                scope_code=s.scope_code,
                is_granted=s.is_granted,
                granted_at=s.granted_at,
                revoked_at=s.revoked_at,
            )
            for s in auth.scopes
        ],
        created_at=auth.created_at,
    )


# --- Verification ---


@router.post(
    "/verification/start",
    response_model=VerificationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def start_verification(
    company_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.verify"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VerificationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    record = await company_verification_service.start_verification(
        db,
        company=company,
        settings=settings,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return VerificationResponse.model_validate(record, from_attributes=True)


@router.get("/verification", response_model=VerificationResponse | None)
async def get_latest_verification(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.verification.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VerificationResponse | None:
    await _get_scoped_company(company_id, current_user, db)
    record = (
        await db.execute(
            select(CompanyVerification)
            .where(CompanyVerification.company_id == company_id)
            .order_by(CompanyVerification.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return VerificationResponse.model_validate(record, from_attributes=True) if record else None


@router.get("/verification/history", response_model=list[VerificationResponse])
async def get_verification_history(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.verification.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[VerificationResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(CompanyVerification)
            .where(CompanyVerification.company_id == company_id)
            .order_by(CompanyVerification.created_at.desc())
        )
    ).scalars().all()
    return [VerificationResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/verification/{verification_id}/review",
    response_model=VerificationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def review_verification(
    company_id: uuid.UUID,
    verification_id: uuid.UUID,
    payload: VerificationReviewRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.verification.review"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VerificationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    verification = (
        await db.execute(
            select(CompanyVerification).where(
                CompanyVerification.id == verification_id,
                CompanyVerification.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if verification is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification not found")
    ip, ua = _meta(request)
    updated = await company_verification_service.review_verification(
        db,
        company=company,
        verification=verification,
        decision=payload.decision,
        reason=payload.reason,
        reviewer_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return VerificationResponse.model_validate(updated, from_attributes=True)


# --- Representatives ---


@router.post(
    "/representatives",
    response_model=RepresentativeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_representative(
    company_id: uuid.UUID,
    payload: RepresentativeCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.representatives.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RepresentativeResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    rep = await onboarding_service.add_representative(
        db,
        company=company,
        user_id=payload.user_id,
        full_name=payload.full_name,
        business_email=payload.business_email,
        job_title=payload.job_title,
        phone_number=payload.phone_number,
        representative_type=payload.representative_type,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return RepresentativeResponse.model_validate(rep, from_attributes=True)


@router.get("/representatives", response_model=list[RepresentativeResponse])
async def list_representatives(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.representatives.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[RepresentativeResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(CompanyRepresentative)
            .where(CompanyRepresentative.company_id == company_id)
            .order_by(CompanyRepresentative.created_at.desc())
        )
    ).scalars().all()
    return [RepresentativeResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get("/representatives/{representative_id}", response_model=RepresentativeResponse)
async def get_representative(
    company_id: uuid.UUID,
    representative_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.representatives.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RepresentativeResponse:
    await _get_scoped_company(company_id, current_user, db)
    rep = (
        await db.execute(
            select(CompanyRepresentative).where(
                CompanyRepresentative.id == representative_id,
                CompanyRepresentative.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Representative not found")
    return RepresentativeResponse.model_validate(rep, from_attributes=True)


@router.patch(
    "/representatives/{representative_id}",
    response_model=RepresentativeResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def update_representative(
    company_id: uuid.UUID,
    representative_id: uuid.UUID,
    payload: RepresentativeUpdateRequest,
    current_user: Annotated[User, Depends(require_permissions("companies.representatives.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RepresentativeResponse:
    await _get_scoped_company(company_id, current_user, db)
    rep = (
        await db.execute(
            select(CompanyRepresentative).where(
                CompanyRepresentative.id == representative_id,
                CompanyRepresentative.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Representative not found")
    if payload.full_name:
        rep.full_name = payload.full_name.strip()
    if payload.job_title:
        rep.job_title = payload.job_title.strip()
    if payload.phone_number is not None:
        rep.phone_number = payload.phone_number.strip() or None
    await db.commit()
    await db.refresh(rep)
    return RepresentativeResponse.model_validate(rep, from_attributes=True)


@router.post(
    "/representatives/{representative_id}/review",
    response_model=RepresentativeResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def review_representative(
    company_id: uuid.UUID,
    representative_id: uuid.UUID,
    payload: RepresentativeReviewRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.review"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RepresentativeResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rep = (
        await db.execute(
            select(CompanyRepresentative).where(
                CompanyRepresentative.id == representative_id,
                CompanyRepresentative.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Representative not found")
    ip, ua = _meta(request)
    updated = await onboarding_service.review_representative(
        db,
        company=company,
        rep=rep,
        decision=payload.decision,
        notes=payload.notes,
        reviewer_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return RepresentativeResponse.model_validate(updated, from_attributes=True)


# --- Documents ---


@router.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def upload_document(
    company_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.documents.upload"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    document_type: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> DocumentResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    content = await file.read()
    ip, ua = _meta(request)
    doc = await onboarding_service.upload_document(
        db,
        company=company,
        uploaded_by=current_user.id,
        document_type=document_type,
        filename=file.filename or "document.pdf",
        mime_type=file.content_type or "application/octet-stream",
        content=content,
        ip_address=ip,
        user_agent=ua,
    )
    return DocumentResponse.model_validate(doc, from_attributes=True)


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.documents.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DocumentResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(CompanyDocument)
            .where(CompanyDocument.company_id == company_id)
            .order_by(CompanyDocument.uploaded_at.desc())
        )
    ).scalars().all()
    return [DocumentResponse.model_validate(r, from_attributes=True) for r in rows]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.documents.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    await _get_scoped_company(company_id, current_user, db)
    doc = (
        await db.execute(
            select(CompanyDocument).where(
                CompanyDocument.id == document_id,
                CompanyDocument.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return DocumentResponse.model_validate(doc, from_attributes=True)


@router.post(
    "/documents/{document_id}/review",
    response_model=DocumentResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def review_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: DocumentReviewRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.documents.review"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    doc = (
        await db.execute(
            select(CompanyDocument).where(
                CompanyDocument.id == document_id,
                CompanyDocument.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    ip, ua = _meta(request)
    updated = await onboarding_service.review_document(
        db,
        company=company,
        doc=doc,
        decision=payload.decision,
        reason=payload.reason,
        reviewer_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return DocumentResponse.model_validate(updated, from_attributes=True)


@router.post(
    "/documents/{document_id}/access-url",
    response_model=DocumentAccessUrlResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_document_access_url(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.documents.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentAccessUrlResponse:
    await _get_scoped_company(company_id, current_user, db)
    doc = (
        await db.execute(
            select(CompanyDocument).where(
                CompanyDocument.id == document_id,
                CompanyDocument.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    token, expires = private_storage.generate_signed_token(
        document_id=doc.id, storage_key=doc.storage_key, ttl_seconds=300
    )
    url = (
        f"{settings.BACKEND_URL.rstrip('/')}/api/v1/companies/{company_id}"
        f"/documents/{document_id}/download?token={token}&expires={expires}"
    )
    return DocumentAccessUrlResponse(access_url=url, expires_in_seconds=300)


@router.get("/documents/{document_id}/download")
async def download_document(
    company_id: uuid.UUID,
    document_id: uuid.UUID,
    token: Annotated[str, Query()],
    expires: Annotated[int, Query()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    doc = (
        await db.execute(
            select(CompanyDocument).where(
                CompanyDocument.id == document_id,
                CompanyDocument.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if not private_storage.verify_signed_token(
        document_id=doc.id, storage_key=doc.storage_key, token=token, expires=expires
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")
    content = private_storage.read_file(doc.storage_key)
    return Response(
        content=content,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{doc.original_filename}"'},
    )


# --- Authorization & Consent ---


@router.get("/authorization-templates", response_model=AuthorizationTemplateResponse)
async def get_authorization_templates(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationTemplateResponse:
    await _get_scoped_company(company_id, current_user, db)
    return AuthorizationTemplateResponse(
        version=AUTHORIZATION_TEMPLATE_VERSION,
        legal_notice="Sample authorization & consent template — requires legal review before production use.",
        consent_text=SAMPLE_CONSENT_TEXT,
        scopes=AUTHORIZATION_SCOPE_DEFINITIONS,
    )


@router.post(
    "/authorizations",
    response_model=AuthorizationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def create_authorization(
    company_id: uuid.UUID,
    payload: AuthorizationRequestCreate,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.request"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    rep = (
        await db.execute(
            select(CompanyRepresentative).where(
                CompanyRepresentative.id == payload.representative_id,
                CompanyRepresentative.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Representative not found")
    ip, ua = _meta(request)
    auth = await onboarding_service.request_authorization(
        db,
        company=company,
        representative=rep,
        selected_scopes=payload.selected_scopes,
        consent_accepted=payload.consent_accepted,
        consent_version=payload.consent_version,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return _to_auth_response(auth)


@router.get("/authorizations", response_model=list[AuthorizationResponse])
async def list_authorizations(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AuthorizationResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(CompanyAuthorization)
            .where(CompanyAuthorization.company_id == company_id)
            .order_by(CompanyAuthorization.created_at.desc())
        )
    ).scalars().all()
    return [_to_auth_response(r) for r in rows]


@router.get("/authorizations/{authorization_id}", response_model=AuthorizationResponse)
async def get_authorization(
    company_id: uuid.UUID,
    authorization_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationResponse:
    await _get_scoped_company(company_id, current_user, db)
    auth = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.id == authorization_id,
                CompanyAuthorization.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if auth is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authorization not found")
    return _to_auth_response(auth)


@router.post(
    "/authorizations/{authorization_id}/review",
    response_model=AuthorizationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def review_authorization(
    company_id: uuid.UUID,
    authorization_id: uuid.UUID,
    payload: AuthorizationReviewRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.review"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    auth = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.id == authorization_id,
                CompanyAuthorization.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if auth is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authorization not found")
    ip, ua = _meta(request)
    updated = await onboarding_service.review_authorization(
        db,
        company=company,
        auth=auth,
        decision=payload.decision,
        notes=payload.notes,
        reviewer_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return _to_auth_response(updated)


@router.post(
    "/authorizations/{authorization_id}/revoke",
    response_model=AuthorizationResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def revoke_authorization(
    company_id: uuid.UUID,
    authorization_id: uuid.UUID,
    payload: RevokeRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.revoke"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    auth = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.id == authorization_id,
                CompanyAuthorization.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if auth is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authorization not found")
    ip, ua = _meta(request)
    updated = await onboarding_service.revoke_authorization(
        db,
        company=company,
        auth=auth,
        reason=payload.reason,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return _to_auth_response(updated)


@router.post(
    "/authorizations/{authorization_id}/scopes/{scope_code}/revoke",
    response_model=AuthorizationScopeResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def revoke_authorization_scope(
    company_id: uuid.UUID,
    authorization_id: uuid.UUID,
    scope_code: str,
    payload: RevokeRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.revoke"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthorizationScopeResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    auth = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.id == authorization_id,
                CompanyAuthorization.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if auth is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Authorization not found")
    ip, ua = _meta(request)
    scope = await onboarding_service.revoke_scope(
        db,
        company=company,
        auth=auth,
        scope_code=scope_code,
        reason=payload.reason,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return AuthorizationScopeResponse.model_validate(scope, from_attributes=True)


@router.get("/consents", response_model=list[ConsentResponse])
async def list_consents(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.consent.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ConsentResponse]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(
            select(CompanyConsent)
            .where(CompanyConsent.company_id == company_id)
            .order_by(CompanyConsent.created_at.desc())
        )
    ).scalars().all()
    return [ConsentResponse.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/consents/{consent_id}/withdraw",
    response_model=ConsentResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def withdraw_consent(
    company_id: uuid.UUID,
    consent_id: uuid.UUID,
    payload: RevokeRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.revoke"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    consent = (
        await db.execute(
            select(CompanyConsent).where(
                CompanyConsent.id == consent_id,
                CompanyConsent.company_id == company_id,
            )
        )
    ).scalar_one_or_none()
    if consent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent not found")
    ip, ua = _meta(request)
    updated = await onboarding_service.withdraw_consent(
        db,
        company=company,
        consent=consent,
        reason=payload.reason,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return ConsentResponse.model_validate(updated, from_attributes=True)


# --- Onboarding & Activation ---


@router.post(
    "/onboarding/start",
    response_model=OnboardingResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def start_onboarding(
    company_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.onboarding.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardingResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    record = await onboarding_service.get_or_start_onboarding(
        db,
        company=company,
        actor_user_id=current_user.id,
        start_if_missing=True,
        ip_address=ip,
        user_agent=ua,
    )
    return OnboardingResponse.model_validate(record, from_attributes=True)


@router.get("/onboarding", response_model=OnboardingResponse)
async def get_onboarding(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.onboarding.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardingResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    record = await onboarding_service.get_or_start_onboarding(
        db, company=company, actor_user_id=current_user.id, start_if_missing=True
    )
    return OnboardingResponse.model_validate(record, from_attributes=True)


@router.patch(
    "/onboarding/checklist",
    response_model=OnboardingResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def refresh_onboarding_checklist(
    company_id: uuid.UUID,
    payload: OnboardingChecklistUpdateRequest,
    current_user: Annotated[User, Depends(require_permissions("companies.onboarding.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardingResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    record = await onboarding_service.get_or_start_onboarding(
        db, company=company, actor_user_id=current_user.id, start_if_missing=True
    )
    if payload.notes:
        record.completion_notes = payload.notes.strip()
        await db.commit()
        await db.refresh(record)
    return OnboardingResponse.model_validate(record, from_attributes=True)


@router.post(
    "/onboarding/complete",
    response_model=OnboardingResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def complete_onboarding(
    company_id: uuid.UUID,
    payload: OnboardingChecklistUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.onboarding.manage"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OnboardingResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    record = await onboarding_service.complete_onboarding(
        db,
        company=company,
        notes=payload.notes,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return OnboardingResponse.model_validate(record, from_attributes=True)


@router.post(
    "/activate",
    response_model=CompanySummaryResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def activate_company(
    company_id: uuid.UUID,
    payload: CompanyActivateRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.activate"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompanySummaryResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    updated = await onboarding_service.activate_company(
        db,
        company=company,
        payment_verified=payload.payment_verified,
        reason=payload.reason,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return CompanySummaryResponse(
        id=updated.id,
        legal_name=updated.legal_name,
        trading_name=updated.trading_name,
        registration_number=updated.registration_number,
        country_code=updated.country_code,
        company_status=updated.company_status,
        company_type=updated.company_type,
        incorporation_date=updated.incorporation_date,
        source_code=updated.source.code if updated.source else "",
        source_name=updated.source.name if updated.source else "",
        lifecycle_status=updated.lifecycle_status,
        last_checked_at=updated.last_checked_at,
        created_at=updated.created_at,
    )


@router.post(
    "/lifecycle/suspend",
    response_model=CompanySummaryResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def suspend_company(
    company_id: uuid.UUID,
    payload: RevokeRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.activate"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompanySummaryResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    await transition_company_lifecycle(
        db,
        company=company,
        target_status="SUSPENDED",
        actor_user_id=current_user.id,
        reason=payload.reason,
        ip_address=ip,
        user_agent=ua,
    )
    await db.commit()
    await db.refresh(company)
    return CompanySummaryResponse(
        id=company.id,
        legal_name=company.legal_name,
        trading_name=company.trading_name,
        registration_number=company.registration_number,
        country_code=company.country_code,
        company_status=company.company_status,
        company_type=company.company_type,
        incorporation_date=company.incorporation_date,
        source_code=company.source.code if company.source else "",
        source_name=company.source.name if company.source else "",
        lifecycle_status=company.lifecycle_status,
        last_checked_at=company.last_checked_at,
        created_at=company.created_at,
    )


@router.post(
    "/lifecycle/opt-out",
    response_model=CompanySummaryResponse,
    dependencies=[Depends(verify_csrf_if_cookie_auth)],
)
async def opt_out_company(
    company_id: uuid.UUID,
    payload: RevokeRequest,
    request: Request,
    current_user: Annotated[User, Depends(require_permissions("companies.authorization.revoke"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CompanySummaryResponse:
    company = await _get_scoped_company(company_id, current_user, db)
    ip, ua = _meta(request)
    await transition_company_lifecycle(
        db,
        company=company,
        target_status="OPTED_OUT",
        actor_user_id=current_user.id,
        reason=payload.reason,
        ip_address=ip,
        user_agent=ua,
    )
    await db.commit()
    await db.refresh(company)
    return CompanySummaryResponse(
        id=company.id,
        legal_name=company.legal_name,
        trading_name=company.trading_name,
        registration_number=company.registration_number,
        country_code=company.country_code,
        company_status=company.company_status,
        company_type=company.company_type,
        incorporation_date=company.incorporation_date,
        source_code=company.source.code if company.source else "",
        source_name=company.source.name if company.source else "",
        lifecycle_status=company.lifecycle_status,
        last_checked_at=company.last_checked_at,
        created_at=company.created_at,
    )


@router.get("/audit-logs", response_model=list[AuditTimelineItem])
async def list_company_audit_logs(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.verification.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AuditTimelineItem]:
    await _get_scoped_company(company_id, current_user, db)
    rows = (
        await db.execute(select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(100))
    ).scalars().all()
    cid = str(company_id)
    filtered = [
        r for r in rows if r.resource_id == cid or r.metadata_json.get("company_id") == cid
    ]
    return [AuditTimelineItem.model_validate(r, from_attributes=True) for r in filtered[:50]]
