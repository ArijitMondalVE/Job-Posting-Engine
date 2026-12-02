# Database Migration Guide

## Authoritative Migration Chain

Verified via `alembic heads` and `alembic history` (`backend/migrations/versions/`):

1. `0001_initial`
2. `0002_auth_rbac_audit`
3. `0003_company_intelligence`
4. `0004_verification_consent_onboarding`
5. `0005_domain_dns_email`
6. `0006_indeed_partner_foundation`
7. `0007_ai_job_generation`
8. `0008_job_approval_publishing`
9. `0009_ai_job_modification`
10. `0010_automation_orchestration`
11. `0011_analytics_monitoring` (current single head)

## Safe Execution Procedure

1. Verify single head: `cd backend; .\.venv\Scripts\alembic.exe heads`
2. Test against a disposable local PostgreSQL instance first.
3. Take a NeonDB backup/branch snapshot before upgrading staging or production.
4. Execute `alembic upgrade head` and verify `/api/v1/health/database`.
5. Never run `alembic downgrade` on production after live writes without a verified backup; prefer forward-fix migrations or point-in-time restore.
