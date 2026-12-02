import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password, hash_token, verify_password
from app.database.base import Base
from app.database.session import get_db
from app.integrations.email_providers.dev_email import dev_email_adapter
from app.main import app
from app.models.audit import AuditLog
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.session import PasswordResetToken
from app.models.user import User
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    login_rate_limiter.reset()
    dev_email_adapter.outbox.clear()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _create_user_with_role(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    role_name: str,
    is_active: bool = True,
    is_superuser: bool = False,
) -> User:
    role = (await db.execute(select(Role).where(Role.name == role_name))).scalar_one()
    user = User(
        email=email.lower(),
        full_name=f"{role_name} User",
        hashed_password=hash_password(password),
        is_active=is_active,
        is_verified=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()
    await db.refresh(user)
    return user


# 1 & 3: Successful registration & password hashing
async def test_registration_and_password_hashing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice.Example@Company.com ",
            "full_name": "Alice Example",
            "password": "Password123",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "alice.example@company.com"
    assert data["roles"] == ["VIEWER"]
    assert "hashed_password" not in data

    user = (
        await db_session.execute(select(User).where(User.email == "alice.example@company.com"))
    ).scalar_one()
    assert user.hashed_password != "Password123"
    assert user.hashed_password.startswith("$argon2id$")
    assert verify_password("Password123", user.hashed_password)


# 2: Duplicate email rejection
async def test_duplicate_email_rejected(client: AsyncClient) -> None:
    payload = {
        "email": "dup@example.com",
        "full_name": "Dup User",
        "password": "Password123",
    }
    first = await client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = await client.post(
        "/api/v1/auth/register", json={**payload, "email": "DUP@example.com"}
    )
    assert second.status_code == 409


# 4, 5, 6: Successful login, incorrect password rejection, inactive user rejection
async def test_login_flows(client: AsyncClient, db_session: AsyncSession) -> None:
    await _create_user_with_role(
        db_session, email="active@example.com", password="Password123", role_name="VIEWER"
    )
    await _create_user_with_role(
        db_session,
        email="inactive@example.com",
        password="Password123",
        role_name="VIEWER",
        is_active=False,
    )

    ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "active@example.com", "password": "Password123"},
    )
    assert ok.status_code == 200
    assert ok.json()["access_token"]
    assert "refresh_token" in ok.cookies

    bad_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "active@example.com", "password": "WrongPassword1"},
    )
    assert bad_pw.status_code == 401

    inactive = await client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "Password123"},
    )
    assert inactive.status_code == 403


# 7, 8, 19: Access token expiry, invalid token rejection, unauthorized rejection
async def test_token_validation_and_expiry(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user_with_role(
        db_session, email="tok@example.com", password="Password123", role_name="VIEWER"
    )
    settings = get_settings()

    no_token = await client.get("/api/v1/auth/me")
    assert no_token.status_code == 401

    invalid = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"}
    )
    assert invalid.status_code == 401

    expired_payload = {
        "sub": str(user.id),
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
        "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
    }
    expired_token = jwt.encode(
        expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    expired = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert expired.status_code == 401


# 9, 10, 11: Refresh rotation, reuse detection, logout revocation
async def test_refresh_rotation_reuse_and_logout(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user_with_role(
        db_session, email="rot@example.com", password="Password123", role_name="VIEWER"
    )
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "rot@example.com", "password": "Password123"},
    )
    assert login_res.status_code == 200
    old_refresh = login_res.cookies["refresh_token"]
    csrf1 = login_res.cookies["csrf_token"]

    # Rotate refresh token
    rot_res = await client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf1},
        json={},
    )
    assert rot_res.status_code == 200
    new_refresh = rot_res.cookies["refresh_token"]
    csrf2 = rot_res.cookies["csrf_token"]
    assert new_refresh != old_refresh

    # Reuse old refresh token -> 401 and revokes active sessions
    reuse_res = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": old_refresh, "csrf_token": csrf1},
        headers={"X-CSRF-Token": csrf1},
        json={},
    )
    assert reuse_res.status_code == 401

    # Even the previously valid rotated token is now revoked due to reuse detection
    after_reuse = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": new_refresh, "csrf_token": csrf2},
        headers={"X-CSRF-Token": csrf2},
        json={},
    )
    assert after_reuse.status_code == 401

    # Fresh login + logout revokes token
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "rot@example.com", "password": "Password123"},
    )
    csrf3 = login2.cookies["csrf_token"]
    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf3},
        json={},
    )
    assert logout_res.status_code == 200
    after_logout = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": login2.cookies["refresh_token"], "csrf_token": csrf3},
        headers={"X-CSRF-Token": csrf3},
        json={},
    )
    assert after_logout.status_code == 401


# 12 & 20: Current user endpoint & cross-user session isolation
async def test_me_and_cross_user_sessions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user_with_role(
        db_session, email="u1@example.com", password="Password123", role_name="VIEWER"
    )
    await _create_user_with_role(
        db_session, email="u2@example.com", password="Password123", role_name="VIEWER"
    )

    l1 = await client.post(
        "/api/v1/auth/login", json={"email": "u1@example.com", "password": "Password123"}
    )
    t1 = l1.json()["access_token"]
    l2 = await client.post(
        "/api/v1/auth/login", json={"email": "u2@example.com", "password": "Password123"}
    )
    t2 = l2.json()["access_token"]

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t1}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "u1@example.com"

    s1 = await client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {t1}"})
    s2 = await client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {t2}"})
    assert len(s1.json()) == 1
    assert len(s2.json()) == 1
    assert s1.json()[0]["id"] != s2.json()[0]["id"]


# 13: Password change
async def test_change_password(client: AsyncClient, db_session: AsyncSession) -> None:
    await _create_user_with_role(
        db_session, email="cp@example.com", password="Password123", role_name="VIEWER"
    )
    login_res = await client.post(
        "/api/v1/auth/login", json={"email": "cp@example.com", "password": "Password123"}
    )
    token = login_res.json()["access_token"]

    res = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={"current_password": "Password123", "new_password": "NewPassword456"},
    )
    assert res.status_code == 200

    old_login = await client.post(
        "/api/v1/auth/login", json={"email": "cp@example.com", "password": "Password123"}
    )
    assert old_login.status_code == 401
    new_login = await client.post(
        "/api/v1/auth/login", json={"email": "cp@example.com", "password": "NewPassword456"}
    )
    assert new_login.status_code == 200


# 14: Password reset token expiry and single-use behavior
async def test_password_reset_single_use_and_expiry(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _create_user_with_role(
        db_session, email="reset@example.com", password="Password123", role_name="VIEWER"
    )
    req_res = await client.post(
        "/api/v1/auth/forgot-password", json={"email": "reset@example.com"}
    )
    assert req_res.status_code == 200
    assert len(dev_email_adapter.outbox) == 1
    raw_token = dev_email_adapter.outbox[0].body.split("token=")[-1]

    # Complete reset
    reset_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "ResetPassword789"},
    )
    assert reset_res.status_code == 200

    # Single-use: second attempt fails
    reuse_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPassword999"},
    )
    assert reuse_res.status_code == 400

    # Expired token fails
    expired_raw = "expired-token-value-1234567890"
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(expired_raw),
            expires_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    await db_session.commit()
    exp_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": expired_raw, "new_password": "ExpiredTry999"},
    )
    assert exp_res.status_code == 400


# 15, 16, 17, 18: RBAC permissions and tenant isolation
async def test_rbac_permissions_and_company_scope(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _create_user_with_role(
        db_session,
        email="admin@example.com",
        password="Password123",
        role_name="SUPER_ADMIN",
        is_superuser=True,
    )
    await _create_user_with_role(
        db_session, email="jm@example.com", password="Password123", role_name="JOB_MANAGER"
    )
    viewer = await _create_user_with_role(
        db_session, email="viewer@example.com", password="Password123", role_name="VIEWER"
    )
    rep = await _create_user_with_role(
        db_session,
        email="rep@example.com",
        password="Password123",
        role_name="COMPANY_REPRESENTATIVE",
    )

    allowed_company = uuid.uuid4()
    other_company = uuid.uuid4()
    db_session.add(
        UserCompanyAccess(user_id=rep.id, company_id=allowed_company, access_level="representative")
    )
    await db_session.commit()

    async def _token(email: str) -> str:
        res = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": "Password123"}
        )
        return res.json()["access_token"]

    admin_tok = await _token("admin@example.com")
    jm_tok = await _token("jm@example.com")
    viewer_tok = await _token("viewer@example.com")
    rep_tok = await _token("rep@example.com")

    # 15: SUPER_ADMIN can manage settings and assign roles
    assert (
        await client.get(
            "/api/v1/rbac/admin/settings-check",
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/rbac/users/{viewer.id}/roles",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"role_name": "JOB_MANAGER"},
        )
    ).status_code == 200

    # 16: JOB_MANAGER cannot manage settings or assign roles
    assert (
        await client.get(
            "/api/v1/rbac/admin/settings-check",
            headers={"Authorization": f"Bearer {jm_tok}"},
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/rbac/roles",
            headers={"Authorization": f"Bearer {jm_tok}"},
        )
    ).status_code == 403

    # 17: VIEWER cannot manage settings or assign roles
    assert (
        await client.get(
            "/api/v1/rbac/admin/settings-check",
            headers={"Authorization": f"Bearer {viewer_tok}"},
        )
    ).status_code == 403

    # 18: COMPANY_REPRESENTATIVE allowed only for assigned company
    assert (
        await client.get(
            f"/api/v1/rbac/companies/{allowed_company}/scope-check",
            headers={"Authorization": f"Bearer {rep_tok}"},
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/rbac/companies/{other_company}/scope-check",
            headers={"Authorization": f"Bearer {rep_tok}"},
        )
    ).status_code == 403

    # Audit log recorded events
    audits = (await db_session.execute(select(AuditLog))).scalars().all()
    assert len(audits) >= 5
