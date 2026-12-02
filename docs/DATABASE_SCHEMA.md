# Database Schema (Phase 1)

## Current State

Phase 1 establishes:
- Async **NeonDB** (serverless PostgreSQL) connectivity via SQLAlchemy 2 (`postgresql+asyncpg`) with automatic URL/SSL normalization (`build_async_database_config`).
- Declarative base (`app.database.base.Base`).
- Alembic migration environment (`backend/migrations/env.py`) with baseline revision `0001_initial`.

No business domain tables are created in Phase 1. Client company, domain, DNS/email, Indeed integration, and job posting tables will be added via Alembic migrations in subsequent phases.
