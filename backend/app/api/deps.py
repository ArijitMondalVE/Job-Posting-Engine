import secrets
import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import decode_token
from app.database.session import get_db
from app.models.user import User
from app.services.auth_service import extract_user_rbac

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Validate Bearer access token and return the authenticated active User."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        payload = decode_token(
            credentials.credentials,
            expected_type="access",
            settings=settings,
        )
        user_id = uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        ) from exc

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    return user


async def require_authenticated_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Explicit alias dependency ensuring an authenticated active user."""
    return current_user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Require that the authenticated user holds at least one of allowed_roles."""

    async def _dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        roles, _, _ = extract_user_rbac(current_user)
        if current_user.is_superuser or "SUPER_ADMIN" in roles:
            return current_user
        if not any(role in roles for role in allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role privileges",
            )
        return current_user

    return _dependency


def require_permissions(*required_permissions: str) -> Callable[..., User]:
    """Require that the authenticated user holds all required_permissions."""

    async def _dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        roles, permissions, _ = extract_user_rbac(current_user)
        if current_user.is_superuser or "SUPER_ADMIN" in roles:
            return current_user
        if not all(perm in permissions for perm in required_permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _dependency


def enforce_company_scope(user: User, company_id: uuid.UUID) -> None:
    """Enforce tenant isolation for company-scoped roles such as COMPANY_REPRESENTATIVE."""
    roles, _, company_ids = extract_user_rbac(user)
    if user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    ):
        return
    if company_id not in company_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for this company scope",
        )


def verify_csrf_if_cookie_auth(request: Request) -> None:
    """Verify double-submit CSRF token when refresh_token cookie is used."""
    refresh_cookie = request.cookies.get("refresh_token")
    if not refresh_cookie:
        return
    csrf_cookie = request.cookies.get("csrf_token")
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed",
        )
