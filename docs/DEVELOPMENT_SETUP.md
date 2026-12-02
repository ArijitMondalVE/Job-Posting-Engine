# Local Development Setup (Windows 11 PowerShell)

## Prerequisites

- Python 3.12+
- `uv` (recommended Python package manager): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Node.js 20+ and `pnpm`
- A **NeonDB** database project (paste your Neon connection string into `.env` as `DATABASE_URL`)
- Docker Desktop (for Redis or full-stack containerized runs)

## 1. Environment Configuration

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env` to your NeonDB connection string (both `postgresql://...?sslmode=require` and `postgresql+asyncpg://...?sslmode=require` are supported).

## 2. Run Everything with Docker Compose

```powershell
docker compose up --build
```

To run with production overrides (no exposed PostgreSQL/Redis ports):

```powershell
docker compose -f docker-compose.yml -f infrastructure/deployment/docker-compose.prod.yml up --build -d
```

## 3. Run Locally Without Docker (PowerShell)

### Backend

```powershell
cd backend
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Celery Worker (New PowerShell Terminal)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app worker --loglevel=info --pool=solo -Q company_discovery,company_verification,domain_provisioning,ai_generation,job_publishing,job_synchronization,notifications
```

### Frontend (New PowerShell Terminal)

```powershell
cd frontend
pnpm install
pnpm dev
```

## 4. Running Tests

### Backend

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pytest
```

### Frontend

```powershell
cd frontend
pnpm test
pnpm build
```


## Phase 10 Celery Queues & Orchestration Environment
- Orchestration queues: `orchestration`, `orchestration_events`, `orchestration_scheduled`, `orchestration_recovery` (`backend/app/workers/orchestration_tasks.py`).
- Key environment flags: `AUTOMATION_ENABLED`, `AUTOMATION_MAX_CONCURRENT_WORKFLOWS`, `AUTOMATION_WORKER_LEASE_SECONDS`, `AUTOMATION_SCHEDULER_ENABLED`.


## Phase 11 — Analytics & Monitoring Environment Variables

- `ANALYTICS_ENABLED` (default `true`)
- `ANALYTICS_REFRESH_INTERVAL_SECONDS` (default `300`)
- `ANALYTICS_SNAPSHOT_RETENTION_DAYS` (default `90`)
- `MONITORING_ENABLED` (default `true`)
- `MONITORING_HEALTH_CHECK_INTERVAL_SECONDS` (default `60`)
- `MONITORING_ALERT_EVALUATION_INTERVAL_SECONDS` (default `120`)
- `MONITORING_QUEUE_BACKLOG_WARNING_THRESHOLD` (default `50`)
- `MONITORING_QUEUE_BACKLOG_CRITICAL_THRESHOLD` (default `200`)
- `REPORT_MAX_EXPORT_ROWS` (default `10000`)
- `REPORT_RETENTION_DAYS` (default `30`)

Run Alembic migrations to reach `0011_analytics_monitoring`:
```powershell
cd backend; .\.venv\Scripts\alembic.exe upgrade head
```


## Phase 12 — Production Security & Deployment Configuration

- `ALLOWED_ORIGINS` (comma-separated approved CORS origins)
- `EXPOSE_API_DOCS` (`false` in production by default)
- `DB_POOL_SIZE` (default `10`), `DB_MAX_OVERFLOW` (default `10`), `DB_POOL_TIMEOUT` (default `30`)
- `AUTH_RATE_LIMIT_ENABLED` (default `true`), `AUTH_RATE_LIMIT_REQUESTS` (default `60`), `AUTH_RATE_LIMIT_WINDOW_SECONDS` (default `60`)
- `MAX_REQUEST_BODY_BYTES` (default `15728640`)
- `SCHEDULED_REPORT_DELIVERY_ENABLED` (default `false`)

Docker production stack:
```powershell
docker compose -f docker-compose.yml -f infrastructure/deployment/docker-compose.prod.yml config
```
