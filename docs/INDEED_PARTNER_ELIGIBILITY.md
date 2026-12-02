# Indeed ATS Partner Eligibility Assessment

**Assessment Date:** 2026-12-01  
**Target Integration:** Indeed Job Sync API (Official ATS Partner Program)

## 1. Executive Summary

This platform **does not yet automatically qualify** as an approved Indeed ATS Partner. Phase 6 establishes the technical, compliance, and architectural foundation required to apply for and integrate with Indeed's Partner Console, while keeping production job publishing **disabled** until Phase 7/8 job inventory, career-site hosting/validation, and Indeed's written partner approval are complete.

## 2. Detailed Requirement Assessment

| Requirement | Status | Notes & Gaps |
| --- | --- | --- |
| Authoritative job records per client | **Not Yet Supported** | Job inventory & approval models belong to Phase 7. |
| Host or manage client career-site job pages | **Partially Supported** | Phase 5 manages client domains/DNS; career-site job page hosting/validation is tracked in `IndeedCareerSiteReadiness` but job pages are built in Phase 7/8. |
| Comprehensive inventory of eligible client jobs | **Not Yet Supported** | Scheduled for Phase 7. |
| Indeed job data matches public career-site data | **Not Yet Supported** | Depends on Phase 7 job inventory + career-site URL validation. |
| Promptly sync changes & expirations (<15 min) | **Partially Supported** | Celery `indeed_sync` queue and `IndeedSyncCheckpoint` / `IndeedSyncEvent` foundation exist; live SLA requires production measurement. |
| Client integration management & opt-out | **Supported** | Explicit `IndeedClientIntegration` opt-out, immediate sync blocking, and job expiry reconciliation are implemented. |
| Application-related workflows (Indeed Apply) | **Not Yet Supported** | Tracked separately in `IndeedPartnerConfig.indeed_apply_status`; deferred to later phases. |
| Distinguish direct employers vs staffing/recruiting | **Supported** | `IndeedEmployerMapping.employer_type` (`DIRECT_EMPLOYER` vs `STAFFING_AGENCY`). |
| Provide Indeed with requested client/integration info | **Supported** | `CompanyVerification`, `IndeedEmployerMapping`, and `AuditLog` maintain verifiable provenance. |

## 3. External Approval & Operational Dependencies

1. **Indeed Partner Console Application**: Formal partner review, signed Job Sync Developer Agreement, and provisioning of `job_sync_service_status = APPROVED`.
2. **Sandbox & Production OAuth Credentials**: Two-legged OAuth `client_id` and `client_secret` issued by Indeed.
3. **Phase 7 & Phase 8 Completion**: Internal authoritative job inventory, career-site public job URLs, and employer approval workflows must be completed before enabling production publishing.
