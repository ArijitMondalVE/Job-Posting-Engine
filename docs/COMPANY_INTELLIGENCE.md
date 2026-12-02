# Company Intelligence & Commercial Register Integration

## 1. Registry Adapter Architecture

All commercial register integrations implement `BaseRegistryAdapter` ([base.py](file:///c:/Users/arijitmondal/OneDrive%20-%20virtualemployee%20P%20Ltd/Projects/Demo/AutomatedJobPostingEngine/backend/app/integrations/registries/base.py)):
- `search_companies()`
- `get_company_details()`
- `normalize_company()`
- `validate_response()`
- `get_source_metadata()`

`CompanyDiscoveryService` interacts only with `BaseRegistryAdapter`, keeping provider-specific HTTP, auth, and payload parsing isolated inside each adapter.

## 2. Official Registry Sources & Licensing

### UK Companies House (`companies_house`, Country: `GB`)
- **Documentation**: https://developer.company-information.service.gov.uk/
- **Authentication**: HTTP Basic Auth using `COMPANIES_HOUSE_API_KEY` (username = API key, password = empty).
- **Rate Limits**: 600 requests per 5 minutes per application.
- **Error Handling**: Explicit handling for `400`, `401`, `403`, `404`, `429`, `5xx`, timeouts, and invalid JSON. Only transient errors (`429`, `5xx`, timeouts, connection errors) are retried with exponential backoff.
- **Local/Test Fallback**: When `COMPANIES_HOUSE_API_KEY` is unset, `MockCompaniesHouseAdapter` is used for tests and offline development.

### German Handelsregister (`handelsregister_de`, Country: `DE`)
- **Documentation**: https://www.handelsregister.de/rp_web/welcome.xhtml
- **Licensing & Access Limitations**: Official automated bulk/API commercial access to German commercial registers requires formal portal/API registration, legal-use approval, and per-retrieval fees. Therefore, `GermanHandelsregisterAdapter` is implemented as a tested interface & mock adapter; **live German register integration is not claimed operational in Phase 3**.
- **Note on Third-Party Aggregators**: Unofficial scraping is never used, and OpenCorporates is excluded unless an explicit commercial redistribution license is obtained.

## 3. Normalization & Duplicate Handling

- Registration numbers are preserved as strings (retaining leading zeros).
- Country codes are normalized to ISO 3166-1 alpha-2 (`GB`, `DE`).
- Deterministic identity matching uses `(country_code, source_id, registration_number)`.
- Existing records are updated non-destructively (valid fields are never overwritten with `null`).
- Provenance snapshots (`CompanyRegistryRecord`) store normalized JSON + `source_payload_hash` and `last_checked_at`.

## 4. Celery & Redis Caching

- **Celery Queue**: `company_discovery` (`discover_companies_task`, `refresh_company_task`). `DiscoveryJob` in NeonDB/PostgreSQL is the permanent source of truth for discovery history.
- **Redis Caching**: Selective caching with explicit keys and TTLs:
  - `registry_sources:active` (TTL 300s)
  - `company:search:<scope>:<hash>` (TTL 120s)
  - `company:detail:<scope>:<company_id>` (TTL 120s)
  - Cache entries are invalidated after discovery imports and company refreshes. Errors are never cached.

## 5. PowerShell Configuration

```powershell
# Add your Companies House API key to .env (optional for mock testing)
# COMPANIES_HOUSE_API_KEY=your-companies-house-rest-api-key

cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
```
