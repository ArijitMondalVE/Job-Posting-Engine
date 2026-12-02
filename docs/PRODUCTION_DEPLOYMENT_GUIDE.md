# Production Deployment Guide

## Architecture Overview

- **Frontend**: React 18 + Vite SPA deployed on Vercel (`frontend/vercel.json` provides SPA rewrites and security headers) or Nginx (`infrastructure/docker/frontend.Dockerfile` + `frontend/nginx.conf`).
- **Backend API**: FastAPI + Uvicorn (`--workers 4`) via `infrastructure/docker/backend.Dockerfile` running as non-root `appuser` with `/api/v1/health` `HEALTHCHECK`.
- **Background Workers**: Celery worker (`celery_worker`) consuming all 14 queues defined in `TASK_QUEUES`, plus a single Celery beat scheduler (`celery_beat`).
- **Database & Cache**: NeonDB (PostgreSQL with SSL) and Managed Redis.

## Controlled Release Sequence

1. Verify all backend (`pytest`, `ruff`, `alembic heads`) and frontend (`pnpm build`, `pnpm test`) checks pass.
2. Provision production secrets in the hosting secret manager (never commit `.env`).
3. Take a NeonDB backup/snapshot prior to running migrations.
4. Run `alembic upgrade head` against staging first, verify schema and application health, then run against production only with explicit approval.
5. Deploy `backend`, `celery_worker`, and a single `celery_beat` instance using `docker-compose.yml` + `infrastructure/deployment/docker-compose.prod.yml` (or cloud equivalents).
6. Deploy `frontend` to Vercel with `VITE_API_BASE_URL` pointing to the production backend API and `ALLOWED_ORIGINS` / `FRONTEND_URL` matching the Vercel origin.
7. Keep `INDEED_PRODUCTION_PUBLISHING_ENABLED=false` and external providers on `mock` until partner approvals and credentials are verified.
