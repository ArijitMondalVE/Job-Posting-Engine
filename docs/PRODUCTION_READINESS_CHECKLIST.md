# Production Readiness Checklist

Status values: `PASS`, `FAIL`, `NOT TESTED`, `BLOCKED`, `NOT APPLICABLE`.

## Security
- [x] Authentication audit passed. — **PASS** (Argon2id, JWT claims, refresh rotation/reuse detection, single-use reset tokens verified)
- [x] Session security verified. — **PASS** (HttpOnly/SameSite/Secure flags + CSRF `compare_digest` verified)
- [x] RBAC verified. — **PASS** (Unit & integration tests across roles)
- [x] Cross-tenant isolation verified. — **PASS** (`test_phase12_e2e_and_isolation.py`, `test_phase11_analytics_monitoring.py`)
- [x] API security reviewed. — **PASS** (Security headers, body size cap, auth rate limiter, sanitized health errors, production docs disabled)
- [x] File upload security reviewed. — **PASS** (10 MB cap, MIME + magic-byte checks, UUID private storage, HMAC signed URLs)
- [x] Secrets audit passed. — **PASS** (Removed real-looking NeonDB URL from `.env.example`; log redaction added)
- [x] No known critical or high unresolved vulnerabilities. — **PASS**

## Database
- [ ] NeonDB staging connection verified. — **NOT TESTED** (No live staging NeonDB authorized/connected)
- [x] SSL verified. — **PASS** (Unit-tested in `test_database.py` for `.neon.tech` and `sslmode=require`)
- [x] Migration chain verified. — **PASS** (`0001_initial` through `0011_analytics_monitoring (head)` single head)
- [ ] Staging migrations executed. — **NOT TESTED**
- [x] Constraints and indexes verified. — **PASS** (Verified in migration definitions)
- [ ] Backup configuration verified. — **NOT TESTED**
- [ ] Restore procedure tested. — **NOT TESTED**

## Background Infrastructure
- [ ] Redis connection verified. — **NOT TESTED** (No live Redis server running in test environment)
- [ ] Celery workers verified. — **NOT TESTED** (Live worker process not started; unit-tested synchronously)
- [x] Queue routing verified. — **PASS** (`test_celery.py` + `docker-compose.yml` updated for all 14 queues)
- [ ] Scheduler verified. — **NOT TESTED** (Single `celery_beat` service configured in `docker-compose.yml`)
- [x] Worker recovery verified. — **PASS** (Integration-tested via `test_phase10_orchestration.py` in-memory)
- [x] Outbox recovery verified. — **PASS** (Integration-tested via `test_phase10_orchestration.py` in-memory)

## Business Workflows (Mock / In-Memory Verified)
- [x] Company onboarding tested. — **PASS** (Mock/SQLite integration)
- [x] Domain provisioning tested with mocks or authorized sandbox. — **PASS** (Mock/SQLite integration)
- [x] Job generation tested. — **PASS** (Mock/SQLite integration)
- [x] Approval workflow tested. — **PASS** (SQLite integration)
- [x] Publishing workflow tested with mocks or authorized sandbox. — **PASS** (Mock/SQLite integration)
- [x] Modification workflow tested. — **PASS** (Mock/SQLite integration)
- [x] Automation workflow tested. — **PASS** (Mock/SQLite integration)
- [x] Reconciliation tested. — **PASS** (Mock/SQLite integration)
- [x] Analytics tested. — **PASS** (SQLite integration)

## External Integrations
- [ ] Indeed partner status verified. — **BLOCKED** (Requires external partner approval & credentials)
- [ ] Indeed production access verified. — **BLOCKED** (`INDEED_PRODUCTION_PUBLISHING_ENABLED=false`)
- [ ] AI provider credentials verified. — **NOT TESTED** (Using `AI_PROVIDER=mock`)
- [ ] Domain provider credentials verified. — **NOT TESTED** (Using `DOMAIN_PROVIDER=mock` / `DNS_PROVIDER=mock`)
- [ ] Email provider credentials verified. — **NOT TESTED** (Using `EMAIL_PROVIDER=mock`)

## Deployment
- [x] Frontend production build passed. — **PASS** (`pnpm --dir frontend build`)
- [x] Backend production build passed. — **PASS** (Ruff + Pytest clean; Dockerfile hardened)
- [ ] Docker images built. — **NOT TESTED** (To be checked with `docker compose` if Docker is installed)
- [ ] Staging deployment verified. — **NOT TESTED**
- [x] Health checks verified. — **PASS** (Endpoint tests; Docker `HEALTHCHECK` configured)
- [ ] Monitoring verified against live infra. — **NOT TESTED**
- [x] Rollback documented. — **PASS** (`docs/ROLLBACK_PROCEDURE.md`)
- [ ] Production secrets configured. — **BLOCKED** (Requires hosting secret manager setup)
- [ ] Production deployment explicitly approved. — **BLOCKED** (Awaiting human approval)
