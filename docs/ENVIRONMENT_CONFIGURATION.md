# Environment Configuration Guide

All configuration is loaded via `pydantic-settings` (`backend/app/core/config.py`). See [.env.example](../.env.example) for the full placeholder template.

## Environment Separation

| Variable | Development | Staging / Production |
|---|---|---|
| `ENVIRONMENT` | `development` | `staging` / `production` |
| `DEBUG` | `true` | `false` (enforced in production) |
| `COOKIE_SECURE` | `false` | `true` (enforced in production) |
| `EXPOSE_API_DOCS` | `true` | `false` |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Approved HTTPS frontend origins |
| `SECRET_KEY` / `JWT_SECRET_KEY` | Local dev values | Secret-manager random >= 32 chars |
| `DATABASE_URL` | Local Postgres or dev branch | Secret-managed NeonDB URL (`sslmode=require`) |
| `INDEED_PRODUCTION_PUBLISHING_ENABLED` | `false` | `false` until partner approval & credentials verified |
| `PUBLISHING_PROVIDER` | `mock` | `indeed` only when approved & configured |
| `AI_PROVIDER` / `DOMAIN_PROVIDER` / `DNS_PROVIDER` / `EMAIL_PROVIDER` | `mock` | Configured live provider only when authorized |
