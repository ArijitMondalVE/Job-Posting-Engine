import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppException
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_reset_token,
    hash_password,
    hash_token,
    normalize_email,
    verify_password,
)
from app.integrations.email_providers.dev_email import dev_email_adapter
from app.models.rbac import Role, UserRole
from app.models.session import PasswordResetToken, RefreshSession
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.audit_service import record_audit_event
from app.services.rbac_seed import seed_roles_and_permissions


def extract_user_rbac(user: User) -> tuple[list[str], list[str], list[uuid.UUID]]:
    """Extract sorted role names, permission names, and company IDs for a user."""
    roles: set[str] = set()
    permissions: set[str] = set()
    for user_role in user.user_roles:
        if user_role.role:
            roles.add(user_role.role.name)
            for rp in user_role.role.role_permissions:
                if rp.permission:
                    permissions.add(rp.permission.name)
    company_ids = [ca.company_id for ca in user.company_access]
    return sorted(roles), sorted(permissions), company_ids


def build_user_response(user: User) -> UserResponse:
    """Map a User ORM instance to a safe UserResponse schema."""
    roles, permissions, company_ids = extract_user_rbac(user)
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_superuser=user.is_superuser,
        roles=roles,
        permissions=permissions,
        company_ids=company_ids,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


async def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


async def register_user(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> User:
    """Register a new user with the default VIEWER role."""
    if not settings.ALLOW_PUBLIC_REGISTRATION:
        raise AppException(
            "Public registration is disabled",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    email = normalize_email(payload.email)
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise AppException(
            "An account with this email already exists",
            status_code=status.HTTP_409_CONFLICT,
        )

    viewer_role = (
        await db.execute(select(Role).where(Role.name == "VIEWER"))
    ).scalar_one_or_none()
    if viewer_role is None:
        await seed_roles_and_permissions(db)
        viewer_role = (
            await db.execute(select(Role).where(Role.name == "VIEWER"))
        ).scalar_one()

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
        is_verified=False,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    db.add(UserRole(user_id=user.id, role_id=viewer_role.id))
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="user.register",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"email": email, "assigned_role": "VIEWER"},
    )
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    *,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[TokenResponse, str]:
    """Authenticate credentials and issue access + refresh tokens."""
    email = normalize_email(payload.email)
    rate_key = f"{ip_address or 'unknown'}:{email}"
    if login_rate_limiter.is_limited(rate_key):
        raise AppException(
            "Too many login attempts. Please try again later.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        login_rate_limiter.record_failure(rate_key)
        await record_audit_event(
            db,
            actor_user_id=user.id if user else None,
            action="auth.login.failed",
            resource_type="user",
            resource_id=str(user.id) if user else None,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"email": email},
        )
        await db.commit()
        raise AppException(
            "Invalid email or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="auth.login.inactive",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        raise AppException(
            "Account is inactive",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    login_rate_limiter.reset(rate_key)
    user.last_login_at = datetime.now(UTC)

    roles, permissions, _ = extract_user_rbac(user)
    access_token, _ = create_access_token(
        user_id=user.id, roles=roles, permissions=permissions, settings=settings
    )
    refresh_token, refresh_jti, refresh_expires_at = create_refresh_token(
        user_id=user.id, settings=settings
    )

    session = RefreshSession(
        user_id=user.id,
        token_hash=hash_token(refresh_token),
        jti=refresh_jti,
        expires_at=refresh_expires_at,
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
    )
    db.add(session)
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.login.success",
        resource_type="session",
        resource_id=refresh_jti,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()
    await db.refresh(user)

    token_response = TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_response(user),
    )
    return token_response, refresh_token


async def refresh_user_session(
    db: AsyncSession,
    raw_refresh_token: str,
    *,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[TokenResponse, str]:
    """Validate and rotate a refresh token, detecting reuse."""
    try:
        payload = decode_token(raw_refresh_token, expected_type="refresh", settings=settings)
    except ValueError as exc:
        raise AppException(str(exc), status_code=status.HTTP_401_UNAUTHORIZED) from exc

    token_digest = hash_token(raw_refresh_token)
    session = (
        await db.execute(
            select(RefreshSession).where(RefreshSession.token_hash == token_digest)
        )
    ).scalar_one_or_none()

    if session is None:
        raise AppException("Invalid refresh session", status_code=status.HTTP_401_UNAUTHORIZED)

    now = datetime.now(UTC)
    if session.revoked_at is not None:
        # Reuse detected: revoke all active sessions for this user.
        await db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == session.user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await record_audit_event(
            db,
            actor_user_id=session.user_id,
            action="auth.refresh.reuse_detected",
            resource_type="session",
            resource_id=str(session.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        raise AppException(
            "Refresh token has already been used or revoked",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if await _ensure_aware(session.expires_at) <= now:
        raise AppException("Refresh session expired", status_code=status.HTTP_401_UNAUTHORIZED)

    user_id = uuid.UUID(str(payload["sub"]))
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppException("User account is unavailable", status_code=status.HTTP_401_UNAUTHORIZED)

    roles, permissions, _ = extract_user_rbac(user)
    new_access_token, _ = create_access_token(
        user_id=user.id, roles=roles, permissions=permissions, settings=settings
    )
    new_refresh_token, new_jti, new_expires_at = create_refresh_token(
        user_id=user.id, settings=settings
    )

    new_session = RefreshSession(
        user_id=user.id,
        token_hash=hash_token(new_refresh_token),
        jti=new_jti,
        expires_at=new_expires_at,
        ip_address=ip_address,
        user_agent=user_agent[:512] if user_agent else None,
    )
    db.add(new_session)
    await db.flush()

    session.revoked_at = now
    session.replaced_by_session_id = new_session.id
    await db.commit()
    await db.refresh(user)

    token_response = TokenResponse(
        access_token=new_access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_response(user),
    )
    return token_response, new_refresh_token


async def logout_user_session(
    db: AsyncSession,
    raw_refresh_token: str | None,
    *,
    actor_user_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Revoke the provided refresh session if present."""
    if not raw_refresh_token:
        return

    token_digest = hash_token(raw_refresh_token)
    session = (
        await db.execute(
            select(RefreshSession).where(RefreshSession.token_hash == token_digest)
        )
    ).scalar_one_or_none()

    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        await record_audit_event(
            db,
            actor_user_id=actor_user_id or session.user_id,
            action="auth.logout",
            resource_type="session",
            resource_id=str(session.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()


async def change_user_password(
    db: AsyncSession,
    user: User,
    *,
    current_password: str,
    new_password: str,
    current_refresh_token: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Verify current password, update hash, and revoke other active sessions."""
    if not verify_password(current_password, user.hashed_password):
        raise AppException(
            "Current password is incorrect",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    user.hashed_password = hash_password(new_password)
    now = datetime.now(UTC)
    current_hash = hash_token(current_refresh_token) if current_refresh_token else None

    stmt = (
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    if current_hash:
        stmt = stmt.where(RefreshSession.token_hash != current_hash)
    await db.execute(stmt)

    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.password_change",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()


async def request_password_reset(
    db: AsyncSession,
    *,
    email: str,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Create a single-use expiring password reset token and dispatch email."""
    normalized = normalize_email(email)
    user = (await db.execute(select(User).where(User.email == normalized))).scalar_one_or_none()
    if user is None or not user.is_active:
        return

    raw_token = generate_reset_token()
    expires_at = datetime.now(UTC) + timedelta(
        minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
    )
    reset_record = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(reset_record)
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.password_reset_request",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()

    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"
    await dev_email_adapter.send_password_reset_email(
        to_email=user.email,
        reset_url=reset_url,
    )


async def complete_password_reset(
    db: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Verify single-use reset token, update password, and revoke active sessions."""
    token_digest = hash_token(raw_token)
    reset_record = (
        await db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_digest)
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if (
        reset_record is None
        or reset_record.used_at is not None
        or await _ensure_aware(reset_record.expires_at) <= now
    ):
        raise AppException(
            "Invalid or expired password reset token",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    user = (
        await db.execute(select(User).where(User.id == reset_record.user_id))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppException("User account is unavailable", status_code=status.HTTP_400_BAD_REQUEST)

    reset_record.used_at = now
    user.hashed_password = hash_password(new_password)

    await db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="auth.password_reset_complete",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()
