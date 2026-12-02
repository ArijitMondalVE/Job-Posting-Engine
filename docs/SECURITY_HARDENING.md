# Security Hardening Guide

## Authentication & Session Security

- **Password Hashing**: Argon2id via `argon2.PasswordHasher()`.
- **Tokens**: Short-lived JWT access tokens (`ACCESS_TOKEN_EXPIRE_MINUTES=15`) with `iss`, `aud`, `jti`, `iat`, `exp`, and `type` claims. Refresh tokens are rotated on every `/api/v1/auth/refresh`, hashed with SHA-256 in `refresh_sessions`, and reuse triggers session revocation.
- **Cookies & CSRF**: `refresh_token` is `HttpOnly`, `SameSite=lax`, and `Secure=true` in production (`COOKIE_SECURE=true`). Double-submit `csrf_token` validation uses `secrets.compare_digest` in `verify_csrf_if_cookie_auth`.
- **Rate Limiting**: `enforce_auth_rate_limit` applies a sliding-window limit (`AUTH_RATE_LIMIT_REQUESTS` / `AUTH_RATE_LIMIT_WINDOW_SECONDS`) to `/api/v1/auth/register`, `/login`, `/forgot-password`, and `/reset-password`.

## API & Transport Hardening

- **Fail-Closed Production Config**: `Settings.validate_production_safety()` aborts startup when `ENVIRONMENT=production` if `DEBUG=true`, default `SECRET_KEY`/`JWT_SECRET_KEY` are present, `JWT_SECRET_KEY` < 32 characters, `COOKIE_SECURE=false`, or `INDEED_PRODUCTION_PUBLISHING_ENABLED=true` with `PUBLISHING_PROVIDER=mock`.
- **Security Headers & Body Cap**: `SecurityHeadersAndRequestIdMiddleware` sets `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Strict-Transport-Security` (production), and enforces `MAX_REQUEST_BODY_BYTES`.
- **OpenAPI Exposure**: `/api/docs`, `/api/redoc`, and `/api/openapi.json` are disabled when `ENVIRONMENT=production` unless `EXPOSE_API_DOCS=true`.
- **Log Redaction**: `StructuredFormatter` propagates `request_id` and redacts Bearer tokens, database passwords, and secret/token/api_key fields.
