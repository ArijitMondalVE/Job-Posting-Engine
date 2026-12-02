import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import enforce_company_scope, require_permissions, verify_csrf_if_cookie_auth
from app.database.session import get_db
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.schemas.auth import MessageResponse, RoleAssignRequest, UserResponse
from app.services.audit_service import record_audit_event
from app.services.auth_service import build_user_response, extract_user_rbac

router = APIRouter(prefix="/rbac", tags=["RBAC"])


@router.get("/roles", summary="List configured RBAC roles")
async def list_roles(
    _current_user: Annotated[User, Depends(require_permissions("roles.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[dict[str, str]]:
    roles = (await db.execute(select(Role).order_by(Role.name))).scalars().all()
    return [{"id": str(r.id), "name": r.name, "description": r.description} for r in roles]


@router.get(
    "/users",
    response_model=list[UserResponse],
    summary="List users and their assigned RBAC roles",
)
async def list_rbac_users(
    _current_user: Annotated[User, Depends(require_permissions("users.read", "roles.read"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[UserResponse]:
    users = (
        await db.execute(select(User).order_by(User.created_at.desc()).limit(limit))
    ).scalars().all()
    return [build_user_response(u) for u in users]


@router.post(
    "/users/{user_id}/roles",
    response_model=UserResponse,
    summary="Assign a role to a user",
)
async def assign_role_to_user(
    user_id: uuid.UUID,
    payload: RoleAssignRequest,
    request: Request,
    actor: Annotated[User, Depends(require_permissions("roles.assign"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    verify_csrf_if_cookie_auth(request)
    actor_roles, _, _ = extract_user_rbac(actor)
    if payload.role_name == "SUPER_ADMIN" and not (
        actor.is_superuser or "SUPER_ADMIN" in actor_roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SUPER_ADMIN may assign SUPER_ADMIN role",
        )

    target_user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    role = (
        await db.execute(select(Role).where(Role.name == payload.role_name))
    ).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    existing = (
        await db.execute(
            select(UserRole).where(UserRole.user_id == target_user.id, UserRole.role_id == role.id)
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(UserRole(user_id=target_user.id, role_id=role.id))
        await record_audit_event(
            db,
            actor_user_id=actor.id,
            action="rbac.role_assign",
            resource_type="user",
            resource_id=str(target_user.id),
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"role": role.name},
        )
        await db.commit()
        await db.refresh(target_user)

    return build_user_response(target_user)


@router.delete(
    "/users/{user_id}/roles/{role_name}",
    response_model=UserResponse,
    summary="Remove a role from a user",
)
async def remove_role_from_user(
    user_id: uuid.UUID,
    role_name: str,
    request: Request,
    actor: Annotated[User, Depends(require_permissions("roles.assign"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    verify_csrf_if_cookie_auth(request)
    actor_roles, _, _ = extract_user_rbac(actor)
    if role_name == "SUPER_ADMIN" and not (
        actor.is_superuser or "SUPER_ADMIN" in actor_roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SUPER_ADMIN may remove SUPER_ADMIN role",
        )
    if user_id == actor.id and role_name == "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove your own SUPER_ADMIN role",
        )

    target_user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    role = (await db.execute(select(Role).where(Role.name == role_name))).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    link = (
        await db.execute(
            select(UserRole).where(UserRole.user_id == target_user.id, UserRole.role_id == role.id)
        )
    ).scalar_one_or_none()
    if link is not None:
        await db.delete(link)
        await record_audit_event(
            db,
            actor_user_id=actor.id,
            action="rbac.role_remove",
            resource_type="user",
            resource_id=str(target_user.id),
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"role": role.name},
        )
        await db.commit()
        await db.refresh(target_user)

    return build_user_response(target_user)


@router.get(
    "/companies/{company_id}/scope-check",
    response_model=MessageResponse,
    summary="Verify tenant scope access for a company ID",
)
async def check_company_scope(
    company_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_permissions("companies.read"))],
) -> MessageResponse:
    enforce_company_scope(current_user, company_id)
    return MessageResponse(message=f"Authorized for company {company_id}")


@router.get(
    "/admin/settings-check",
    response_model=MessageResponse,
    summary="Verify system settings management permission",
)
async def check_settings_access(
    _current_user: Annotated[User, Depends(require_permissions("settings.manage"))],
) -> MessageResponse:
    return MessageResponse(message="Authorized for settings management")
