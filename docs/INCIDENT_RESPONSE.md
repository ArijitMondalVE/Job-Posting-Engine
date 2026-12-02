# Incident Response Runbook

## Triage Signals

- **API Health**: `GET /api/v1/health` (liveness), `GET /api/v1/health/database`, `GET /api/v1/health/redis`.
- **Monitoring Dashboard**: `GET /api/v1/monitoring/health` and `GET /api/v1/monitoring/alerts`.
- **Correlation**: Trace `X-Request-ID` response headers across structured JSON logs.

## Common Incidents

1. **Database Unavailable**: Verify NeonDB status, SSL config, and `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` limits. `/api/v1/health` remains `200 OK` while `/api/v1/health/database` returns `503`.
2. **Redis / Celery Backlog**: Check `GET /api/v1/monitoring/queues` and `celery_worker` logs. Confirm only one `celery_beat` instance is running.
3. **Ambiguous Indeed Publishing (`PUBLISH_STATUS_UNKNOWN`)**: Do not manually re-publish; run reconciliation (`POST /api/v1/publishing/requests/{id}/reconcile`) so idempotency keys prevent duplicate postings.
4. **Suspected Credential Exposure**: Rotate affected secrets immediately in the hosting secret manager, revoke active refresh sessions if JWT keys rotated, and review `audit_logs`.
