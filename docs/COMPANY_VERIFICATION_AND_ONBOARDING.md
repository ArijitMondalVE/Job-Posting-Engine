# Company Verification, Consent & Onboarding

## 1. Controlled Company Lifecycle

All transitions are enforced on the backend by `transition_company_lifecycle()` ([company_lifecycle_service.py](file:///c:/Users/arijitmondal/OneDrive%20-%20virtualemployee%20P%20Ltd/Projects/Demo/AutomatedJobPostingEngine/backend/app/services/company_lifecycle_service.py)):

`DISCOVERED → VERIFICATION_PENDING → VERIFIED → AUTHORIZATION_PENDING → AUTHORIZED → ONBOARDED → ACTIVE_PAID_CLIENT`

Additional states: `VERIFICATION_FAILED`, `VERIFICATION_REQUIRES_REVIEW`, `AUTHORIZATION_REJECTED`, `SUSPENDED`, `OPTED_OUT`.

- Discovered companies remain `DISCOVERED` until verified and authorized.
- `SUSPENDED` and `OPTED_OUT` block future verification, authorization, and onboarding operations.
- `ACTIVE_PAID_CLIENT` requires `ONBOARDED` plus explicit commercial activation (`payment_verified=True`); payment gateway integration is not implemented in Phase 4.

## 2. Verification Policy & Limitations

- `CompanyVerificationService` compares `registration_number`, `legal_name`, `company_status`, and `registered_address` against the configured register adapter.
- Non-live mock sources, missing fields, or mismatches automatically route to `REQUIRES_REVIEW`.
- Manual reviewer decisions (`VERIFIED` / `FAILED`) require a mandatory reason and are preserved in `company_verifications`.
- **Limitation**: Register presence never proves that an individual submitting a form has authority to bind the company.

## 3. Representative Authority & Document Storage

- `CompanyRepresentative` tracks authority separately (`PENDING`, `APPROVED`, `REJECTED`).
- `COMPANY_REPRESENTATIVE` users cannot approve their own company's verification or authorization (self-approval returns `403 Forbidden`).
- `LocalPrivateStorageAdapter` ([storage_service.py](file:///c:/Users/arijitmondal/OneDrive%20-%20virtualemployee%20P%20Ltd/Projects/Demo/AutomatedJobPostingEngine/backend/app/services/storage_service.py)) stores files in `backend/.private_storage/` (outside any public folder), validates MIME types, file size (max 10 MB), and magic-byte signatures, and issues short-lived HMAC-signed download URLs.

## 4. Authorization Scopes & Versioned Consent

- 11 independent scopes (`COMPANY_DATA_PROCESSING`, `COMPANY_DATA_STORAGE`, `DOMAIN_MANAGEMENT`, `DNS_CONFIGURATION`, `BUSINESS_EMAIL_CONFIGURATION`, `JOB_DATA_PROCESSING`, `JOB_CREATION`, `JOB_MODIFICATION`, `JOB_PUBLICATION`, `INDEED_DATA_SHARING`, `AI_ASSISTED_JOB_MODIFICATION`).
- No scopes are preselected or inferred from one another.
- Consent snapshots (`CompanyConsent`) are versioned (`2026-12.v1`) and immutable; withdrawal and revocation are audited.
- **Legal Notice**: Sample authorization & consent templates require legal review before production use.
