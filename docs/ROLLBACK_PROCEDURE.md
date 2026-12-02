# Rollback Procedure

## Component Rollback Steps

1. **Frontend (Vercel / Nginx)**: Promote the previous known-good Vercel deployment or redeploy the previous frontend Docker image tag.
2. **Backend & Celery Workers**: Roll back `backend`, `celery_worker`, and `celery_beat` containers to the previous pinned image tag and restart with `docker compose up -d`.
3. **Feature Flags (Fastest Safety Lever)**: Disable `INDEED_PRODUCTION_PUBLISHING_ENABLED=false`, `AUTOMATION_ENABLED=false`, or `SCHEDULED_REPORT_DELIVERY_ENABLED=false` via environment config and restart services.
4. **Database Migrations**: Do **not** run `alembic downgrade` blindly after production writes. Prefer forward-fix migrations or restoring the pre-migration NeonDB snapshot/branch.
5. **External Providers**: Revert `PUBLISHING_PROVIDER`, `DNS_PROVIDER`, `EMAIL_PROVIDER`, or `AI_PROVIDER` to `mock` / disabled state in staging if an external provider causes failures.
