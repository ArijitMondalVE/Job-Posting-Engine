# Phase 12 — Security Audit & Remediation Plan

## Audit Scope

Complete repository inspection across backend (`FastAPI`, `SQLAlchemy`, `Celery`, `Alembic`, integrations), frontend (`React`, `Vite`), and infrastructure (`Docker`, `Docker Compose`, `.env.example`).

Severity levels: `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFORMATIONAL`.

---

## Audit Findings

| ID | Component | Finding | Severity | Evidence | Risk | Recommended Remediation | Status |
|---|---|---|---|---|---|---|---|
| AUD-01 | Secrets / Config | `.env.example` contains a real-looking NeonDB connection string with embedded credentials on line 29. | **CRITICAL** | `.env.example:29` | Exposure of database credentials in source control; unauthorized DB access. | Replace with a safe placeholder (`postgresql+asyncpg://USER:PASSWORD@HOST/DATABASE?sslmode=require`) and rotate the exposed NeonDB password immediately. | OPEN -> REMEDIATE |
| AUD-02 | Config / Startup | Production startup does not fail closed if `SECRET_KEY` or `JWT_SECRET_KEY` retain default values, `DEBUG=true`, or `COOKIE_SECURE=false` when `ENVIRONMENT=production`. | **HIGH** | `backend/app/core/config.py:24-35`, `backend/app/main.py:19-25` | Forged JWTs, insecure session cookies, or accidental debug/mock operation in production. | Add startup/settings validation in `ENVIRONMENT=production` to fail closed on insecure defaults or missing secrets. | OPEN -> REMEDIATE |
| AUD-03 | API Security | `/api/docs`, `/api/redoc`, and `/api/openapi.json` are unconditionally exposed; no security headers middleware, request size limit, or rate limiting on `/api/v1/auth/*`. | **HIGH** | `backend/app/main.py:30-45`, `backend/app/api/v1/auth.py:84-250` | Credential stuffing/brute force on auth endpoints, oversized payload DoS, and unnecessary schema exposure in production. | Disable OpenAPI docs in production by default, add security headers + max body size middleware, and add rate limiting on auth endpoints. | OPEN -> REMEDIATE |
| AUD-04 | Health Endpoints | `/api/v1/health/database` and `/api/v1/health/redis` return raw `str(exc)` in `detail` on failure. | **MEDIUM** | `backend/app/api/v1/health.py:44,68` | Internal hostnames, ports, or driver details may leak in 503 responses. | Log exception server-side and return generic sanitized detail (`"Database unavailable"` / `"Redis unavailable"`). | OPEN -> REMEDIATE |
| AUD-05 | Logging | Structured JSON logging lacks correlation ID (`request_id`) and credential/token redaction. | **MEDIUM** | `backend/app/core/logging.py:7-20` | Difficult incident correlation and risk of logging sensitive tokens/secrets. | Add `request_id` context propagation (`X-Request-ID`) and redaction filter in `StructuredFormatter`. | OPEN -> REMEDIATE |
| AUD-06 | Docker / Frontend Deployment | `backend.Dockerfile` runs as `root` with no `HEALTHCHECK`; `frontend.Dockerfile` lacks Nginx SPA fallback; `frontend/vercel.json` is missing; `docker-compose.yml` omits newer Celery queues (`orchestration*`, `indeed_sync`, `job_generation`, `job_modification`) and `celery_beat`. | **MEDIUM** | `infrastructure/docker/backend.Dockerfile`, `infrastructure/docker/frontend.Dockerfile`, `docker-compose.yml:52-53` | Root container privileges, 404s on SPA deep routes, and unconsumed Celery queues. | Add non-root user + `HEALTHCHECK`, Nginx SPA config, `frontend/vercel.json`, full queue list, and single `celery_beat` service. | OPEN -> REMEDIATE |
| AUD-07 | CORS | `CORSMiddleware` accepts a single `FRONTEND_URL` and uses `allow_methods=["*"]`, `allow_headers=["*"]`. | **MEDIUM** | `backend/app/main.py:39-45` | Overly permissive CORS methods/headers and inability to configure multiple approved origins. | Support explicit `ALLOWED_ORIGINS` and explicit method/header allowlists. | OPEN -> REMEDIATE |
| AUD-08 | Database Pooling | `create_async_engine` does not specify bounded `pool_size`, `max_overflow`, or `pool_timeout`. | **LOW** | `backend/app/database/session.py:43-49` | Connection exhaustion against NeonDB pooler under load. | Configure bounded `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, and `DB_POOL_TIMEOUT` in `Settings`. | OPEN -> REMEDIATE |
| AUD-09 | CSRF Check | `verify_csrf_if_cookie_auth` compares `csrf_cookie != csrf_header` directly instead of constant-time comparison. | **LOW** | `backend/app/api/deps.py:120` | Minor timing side-channel. | Use `secrets.compare_digest(csrf_cookie, csrf_header)`. | OPEN -> REMEDIATE |
| AUD-10 | Auth & RBAC | Argon2id password hashing, SHA-256 token hashing, JWT `iss`/`aud`/`jti`/`exp` checks, refresh rotation + reuse detection, single-use reset tokens, and RBAC + `enforce_company_scope` are implemented. | **INFORMATIONAL** | `backend/app/core/security.py`, `backend/app/api/deps.py` | Strong baseline authentication and tenant scoping. | Maintain existing controls and expand cross-tenant tests. | VERIFIED |
| AUD-11 | File Upload Security | 10 MB max size, MIME allowlist (`application/pdf`, `image/png`, `image/jpeg`), magic-byte verification, filename sanitization, path traversal guard, UUID-prefixed private storage, and HMAC-signed temporary URLs are implemented. | **INFORMATIONAL** | `backend/app/services/storage_service.py` | Strong baseline upload protection. | Maintain existing controls. | VERIFIED |
| AUD-12 | Celery & External Gates | Celery uses JSON serialization only (no pickle). `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and external providers default to `mock`. | **INFORMATIONAL** | `backend/app/workers/celery_app.py:68-70`, `backend/app/core/config.py:50,64-65,92-94` | Prevents untrusted deserialization and accidental live mutations. | Add Celery task time limits (`task_soft_time_limit`, `task_time_limit`) and document production feature flags. | VERIFIED |

---

## Prioritized Remediation Plan

1. **Immediate (Critical/High)**:
   - Remove real NeonDB URL from `.env.example` (`AUD-01`).
   - Add production fail-closed validation in `Settings` / `lifespan` (`AUD-02`).
   - Disable OpenAPI docs in production, add security headers + request body size guard, and add rate limiting on `/api/v1/auth/*` (`AUD-03`).
2. **Hardening (Medium/Low)**:
   - Sanitize `/health/database` and `/health/redis` error details (`AUD-04`).
   - Add correlation IDs and secret redaction to `StructuredFormatter` (`AUD-05`).
   - Update `CORSMiddleware`, `database/session.py` bounded pooling, `celery_app.py` time limits, and `secrets.compare_digest` (`AUD-07`, `AUD-08`, `AUD-09`, `AUD-12`).
   - Harden `backend.Dockerfile`, `frontend.Dockerfile` + `nginx.conf`, `frontend/vercel.json`, `docker-compose.yml`, and `docker-compose.prod.yml` (`AUD-06`).
3. **Verification & Documentation**:
   - Add comprehensive cross-tenant isolation tests and E2E Scenarios A–G.
   - Produce all required Phase 12 operational, deployment, backup, rollback, and readiness documents.
