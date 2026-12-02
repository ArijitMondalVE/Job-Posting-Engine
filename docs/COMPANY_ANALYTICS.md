# Company Analytics & Tenant Scoping

## Endpoints

- `GET /api/v1/analytics/companies/{company_id}`: Returns company-level profile, job counts, publishing summary, AI generation counts, modification counts, and automation run counts.
- `GET /api/v1/analytics/companies/compare`: Compares metrics across multiple accessible companies (`company_ids` query param or all accessible companies).

## RBAC & Tenant Isolation

- Requires `analytics.company.read`.
- Users without global platform analytics scope (`analytics.platform.read`) are restricted to companies they are scoped to; cross-company requests return HTTP `403 Forbidden`.
- Global administrators (`SUPER_ADMIN`, `OPERATIONS_MANAGER`) can view and compare across all companies.
