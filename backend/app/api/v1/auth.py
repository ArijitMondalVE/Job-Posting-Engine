from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, verify_csrf_if_cookie_auth
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.security import generate_csrf_token
from app.core.security_middleware import enforce_auth_rate_limit
from app.core.turnstile import verify_turnstile_token
from app.database.session import get_db
from app.models.session import RefreshSession
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionInfo,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    build_user_response,
    change_user_password,
    complete_password_reset,
    logout_user_session,
    refresh_user_session,
    register_user,
    request_password_reset,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, refresh_token: str, settings: Settings) -> None:
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    csrf_value = generate_csrf_token()
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN or None,
        max_age=max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_value,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN or None,
        max_age=max_age,
        path="/",
    )
    response.headers["X-CSRF-Token"] = csrf_value


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key="refresh_token",
        domain=settings.COOKIE_DOMAIN or None,
        path="/api/v1/auth",
    )
    response.delete_cookie(
        key="csrf_token",
        domain=settings.COOKIE_DOMAIN or None,
        path="/",
    )


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    return ip, ua


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Register a new user account",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse:
    ip, ua = _client_meta(request)
    await verify_turnstile_token(payload.captcha_token, remote_ip=ip, settings=settings)
    user = await register_user(db, payload, settings=settings, ip_address=ip, user_agent=ua)
    return build_user_response(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Authenticate and issue tokens",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    ip, ua = _client_meta(request)
    await verify_turnstile_token(payload.captcha_token, remote_ip=ip, settings=settings)
    token_response, refresh_token = await authenticate_user(
        db, payload, settings=settings, ip_address=ip, user_agent=ua
    )
    _set_auth_cookies(response, refresh_token, settings)
    return token_response


@router.post("/refresh", response_model=TokenResponse, summary="Rotate refresh token")
async def refresh(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: RefreshRequest | None = None,
) -> TokenResponse:
    verify_csrf_if_cookie_auth(request)
    raw_token = request.cookies.get("refresh_token") or (
        payload.refresh_token if payload else None
    )
    if not raw_token:
        raise AppException("Refresh token missing", status_code=status.HTTP_401_UNAUTHORIZED)

    ip, ua = _client_meta(request)
    token_response, new_refresh_token = await refresh_user_session(
        db, raw_token, settings=settings, ip_address=ip, user_agent=ua
    )
    _set_auth_cookies(response, new_refresh_token, settings)
    return token_response


@router.post("/logout", response_model=MessageResponse, summary="Revoke refresh session")
async def logout(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    payload: LogoutRequest | None = None,
) -> MessageResponse:
    verify_csrf_if_cookie_auth(request)
    raw_token = request.cookies.get("refresh_token") or (
        payload.refresh_token if payload else None
    )
    ip, ua = _client_meta(request)
    await logout_user_session(db, raw_token, ip_address=ip, user_agent=ua)
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserResponse, summary="Get current user profile and RBAC")
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    return build_user_response(current_user)


@router.get("/sessions", response_model=list[SessionInfo], summary="List active user sessions")
async def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SessionInfo]:
    rows = (
        await db.execute(
            select(RefreshSession)
            .where(
                RefreshSession.user_id == current_user.id,
                RefreshSession.revoked_at.is_(None),
            )
            .order_by(RefreshSession.created_at.desc())
        )
    ).scalars().all()
    return [
        SessionInfo(
            id=s.id,
            created_at=s.created_at,
            expires_at=s.expires_at,
            user_agent=s.user_agent,
            ip_address=s.ip_address,
        )
        for s in rows
    ]


@router.post("/change-password", response_model=MessageResponse, summary="Change user password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    ip, ua = _client_meta(request)
    await change_user_password(
        db,
        current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_refresh_token=request.cookies.get("refresh_token"),
        ip_address=ip,
        user_agent=ua,
    )
    return MessageResponse(message="Password updated successfully")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Request password reset token",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    ip, ua = _client_meta(request)
    await verify_turnstile_token(payload.captcha_token, remote_ip=ip, settings=settings)
    await request_password_reset(
        db, email=payload.email, settings=settings, ip_address=ip, user_agent=ua
    )
    return MessageResponse(
        message="If an account exists for that email, a password reset link has been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
    summary="Complete password reset with single-use token",
)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    ip, ua = _client_meta(request)
    await complete_password_reset(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=ip,
        user_agent=ua,
    )
    return MessageResponse(message="Password has been reset successfully")
