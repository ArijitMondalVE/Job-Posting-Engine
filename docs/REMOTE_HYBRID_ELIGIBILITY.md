# Remote & Hybrid Conversion Eligibility (Phase 9)

Implemented in `backend/app/services/job_modification/remote_eligibility_service.py`.

## Evaluation Dimensions
1. **Company Policy**: Checks whether the company explicitly permits `REMOTE` or `HYBRID` work. Missing policy produces `INSUFFICIENT_INFORMATION`.
2. **Job Responsibilities**: Scans for physical attendance / onsite equipment indicators (`warehouse`, `forklift`, `on-site hardware`, `laboratory equipment`, `machinery`, `mandatory onsite`). Roles requiring physical attendance are `INELIGIBLE` for `REMOTE`.
3. **Geographic Eligibility**: Checks documented hiring country and explicit permitted remote regions.
4. **Operational Requirements**: Verifies active company lifecycle (`not SUSPENDED / OPTED_OUT`).

## Outcomes
- `ELIGIBLE`
- `INELIGIBLE`
- `REQUIRES_REVIEW`
- `INSUFFICIENT_INFORMATION`

`REQUIRES_REVIEW` and `INSUFFICIENT_INFORMATION` are never represented as eligible.
