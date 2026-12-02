# Authentication & Role-Based Access Control (RBAC)

## 1. Authentication Architecture

- **Password Hashing**: Argon2id via `argon2-cffi` (`PasswordHasher`). Emails are normalized (`strip().lower()`) before storage and lookup.
- **Access Tokens**: Short-lived JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=15`, HS256) signed with `JWT_SECRET_KEY` and validated with `iss`, `aud`, `exp`, `iat`, `jti`, and `type="access"`. Stored **only in memory** in Zustand (`useAuthStore`), never in `localStorage`.
- **Refresh Tokens & Sessions**: Signed JWTs (`type="refresh"`, `jti`) stored in an **HttpOnly** cookie (`refresh_token`, path `/api/v1/auth`). Only the **SHA-256 hash** (`token_hash`) is stored in `refresh_sessions` alongside `jti`, `expires_at`, `revoked_at`, `replaced_by_session_id`, `ip_address`, and `user_agent`.
- **CSRF Protection**: Double-submit cookie pattern (`csrf_token` cookie + `X-CSRF-Token` header) enforced on cookie-authenticated `/api/v1/auth/refresh` and `/api/v1/auth/logout`.
- **Refresh Rotation & Reuse Detection**: Every `/auth/refresh` issues a new refresh session and revokes the previous one (`replaced_by_session_id`). Presenting a revoked refresh token triggers reuse detection and revokes all active sessions for that user.
- **Rate Limiting**: Sliding-window login rate limiter (`LoginRateLimiter`) per `(ip, email)` with generic `Invalid email or password` errors to prevent account enumeration.

## 2. User, RBAC, and Audit Models

- `users`: UUID primary key, normalized unique `email`, `full_name`, `hashed_password`, `is_active`, `is_verified`, `is_superuser`, timestamps.
- `roles`, `permissions`, `user_roles`, `role_permissions`: Normalized RBAC schema.
- `user_company_access`: Multi-company tenant assignment table (`user_id`, `company_id`, `access_level`) for Phase 3/4 company isolation.
- `refresh_sessions`, `password_reset_tokens`: Hashed session and single-use expiring reset tokens.
- `audit_logs`: Immutable security event records with sanitized metadata (never stores passwords or raw tokens).

## 3. Role & Permission Matrix

| Role | Permissions |
| --- | --- |
| `SUPER_ADMIN` | All permissions (`users.*`, `roles.*`, `companies.*`, `jobs.*`, `analytics.read`, `settings.manage`) |
| `OPERATIONS_MANAGER` | `users.read`, `users.create`, `users.update`, `users.deactivate`, `roles.read`, `companies.*`, `jobs.read`, `analytics.read` |
| `JOB_MANAGER` | `companies.read`, `jobs.read`, `jobs.create`, `jobs.approve`, `jobs.publish`, `analytics.read` |
| `COMPANY_REPRESENTATIVE` | `companies.read`, `companies.update`, `jobs.read`, `jobs.create`, `analytics.read` (scoped to assigned `company_ids`) |
| `VIEWER` | `companies.read`, `jobs.read`, `analytics.read` |

Public registration (`POST /api/v1/auth/register`) always assigns `VIEWER` and never `SUPER_ADMIN`.

## 4. Initial `SUPER_ADMIN` Creation (Windows PowerShell)

Never hardcode a production `SUPER_ADMIN` password. Use the environment-protected CLI after running migrations:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
$env:INITIAL_ADMIN_EMAIL = "admin@yourcompany.com"
$env:INITIAL_ADMIN_NAME = "Platform Administrator"
$env:INITIAL_ADMIN_PASSWORD = "ChooseAStrongPassword123!"
python -m app.cli.create_super_admin
Remove-Item Env:INITIAL_ADMIN_PASSWORD
```

## 5. NeonDB Migration Instructions

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
```

Both `backend/app/database/session.py` and `backend/migrations/env.py` normalize NeonDB `postgresql://...?sslmode=require` URLs for `asyncpg` SSL.
