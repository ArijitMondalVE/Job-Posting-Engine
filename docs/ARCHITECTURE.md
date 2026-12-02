# System Architecture (Phase 1 Foundation)

## Overview

The **Automated Company & Indeed Job Posting Engine** is structured as an independent frontend/backend monorepo backed by PostgreSQL, Redis, and Celery.

## Components

### 1. Frontend (`frontend/`)
- **Framework**: React + TypeScript + Vite.
- **Styling & UI**: Tailwind CSS + shadcn/ui component primitives.
- **State & Data**: TanStack Query for server state (API health polling) and Zustand for shared UI state (responsive sidebar toggle).
- **Routing**: React Router v7 with an `AppShell` layout (`Sidebar`, `Header`, `Outlet`) and placeholder routes for all Phase 2+ modules:
  - `/`, `/companies`, `/domains`, `/integrations`, `/jobs`, `/ai-editor`, `/automation`, `/analytics`, `/settings`.

### 2. Backend (`backend/`)
- **API Layer (`app/api/v1/`)**: Versioned REST endpoints under `/api/v1`.
- **Core (`app/core/`)**: Pydantic v2 `Settings` loaded from `.env`, structured JSON logging, and centralized exception handlers (`AppException`, `HTTPException`, `RequestValidationError`, unhandled exceptions).
- **Database (`app/database/`)**: Async SQLAlchemy 2 engine (`asyncpg`) and `AsyncSession` dependency injection (`get_db`), plus `DeclarativeBase` (`Base`).
- **Migrations (`migrations/`)**: Alembic async migration environment with an initial baseline revision (`0001_initial`).
- **Workers (`app/workers/`)**: Celery application backed by Redis with dedicated queues for future workflows:
  - `company_discovery`, `company_verification`, `domain_provisioning`, `ai_generation`, `job_publishing`, `job_synchronization`, `notifications`.

### 3. Infrastructure (`infrastructure/`, `docker-compose.yml`)
- Multi-container setup for `redis`, `backend`, `celery_worker`, and `frontend`, connected to managed **NeonDB** (serverless PostgreSQL over SSL).
- Production override (`infrastructure/deployment/docker-compose.prod.yml`) removes host port bindings for `redis`.
