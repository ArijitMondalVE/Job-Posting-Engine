# Domain, DNS & Business Email Provisioning

## 1. Security & Authorization Guard

Every domain, DNS, and email operation checks `require_company_domain_scopes()` ([domain_authz_guard.py](file:///c:/Users/arijitmondal/OneDrive%20-%20virtualemployee%20P%20Ltd/Projects/Demo/AutomatedJobPostingEngine/backend/app/services/domain_authz_guard.py)) on the backend:
- Company must exist and not be `SUSPENDED` or `OPTED_OUT`.
- Company must be `VERIFIED`, `AUTHORIZED`, `ONBOARDED`, or `ACTIVE_PAID_CLIENT`.
- Company must hold an active, non-revoked `CompanyAuthorization` with the exact required scopes (`COMPANY_DATA_PROCESSING` + `COMPANY_DATA_STORAGE`, `DOMAIN_MANAGEMENT`, `DNS_CONFIGURATION`, `BUSINESS_EMAIL_CONFIGURATION`). Scopes are never inferred from one another.

## 2. Domain Ownership & Provider Connections

- Domains are validated and normalized to Punycode/ASCII via `normalize_and_validate_domain()`.
- Ownership verification uses cryptographic `DNS_TXT` challenges (`ajpe-verify=...`) stored as SHA-256 hashes with expiry and attempt limits.
- Provider credentials are stored out-of-band via `SecretsManagerAdapter` ([secrets.py](file:///c:/Users/arijitmondal/OneDrive%20-%20virtualemployee%20P%20Ltd/Projects/Demo/AutomatedJobPostingEngine/backend/app/integrations/domains/secrets.py)) — never as plaintext or base64 in PostgreSQL.

## 3. DNS Discovery, Change Plans & Rollback

- `DNSService.sync_records()` preserves external records (`managed_by_platform=False`) and detects duplicate SPF records and CNAME conflicts.
- `DNSChangePlan` captures `previous_value` and generates a `rollback_plan` before execution.
- Separation of duties prevents the plan creator from being the sole approver (unless `SUPER_ADMIN`).
- Destructive `DELETE` items require `confirm_destructive=true`.
- `execute_change_plan()` performs stale-plan detection against current provider records before applying mutations.

## 4. Business Email Configuration

- Supports domain-level MX, SPF (safe merge, never duplicate SPF), DKIM, and DMARC (`p=none` default) planning and verification.
- **Deferred**: Mailbox creation (`EmailMailbox`) is deferred until a live mailbox-provisioning provider is configured.

## 5. Live vs. Mock Providers

- **Cloudflare DNS (`cloudflare`)**: Implemented via Cloudflare v4 REST API when `CLOUDFLARE_API_TOKEN` is configured; falls back to `MockDNSProviderAdapter` in offline/test mode.
- **Registrar & Email**: `MockRegistrarAdapter` and `MockEmailProviderAdapter` are active for tests/dev; domain purchasing is not enabled.
