# Backup and Recovery Procedure

> [!IMPORTANT]
> NeonDB backup retention and Point-In-Time Recovery (PITR) depend on the configured NeonDB plan and have **NOT** been verified against a live NeonDB project in this local environment.

## Documented Recovery Targets (To Be Confirmed Against Live Plan)

- **Backup Mechanism**: NeonDB automated snapshots / branch restore prior to schema migrations.
- **Pre-Migration Rule**: Always create a manual NeonDB branch or snapshot before running `alembic upgrade head` in staging or production.
- **Restoration Steps**:
  1. Pause Celery workers and `celery_beat` to halt background writes.
  2. Restore NeonDB from the target branch/PITR timestamp in the Neon console.
  3. Point `DATABASE_URL` to the restored endpoint (or promote the restored branch).
  4. Verify `/api/v1/health/database` returns `200 OK`, then resume workers.
