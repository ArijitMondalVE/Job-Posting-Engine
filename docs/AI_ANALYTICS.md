# AI Quality Analytics

## Endpoint

- `GET /api/v1/analytics/ai`: Requires `analytics.ai.read`.

## Tracked Metrics

- Total `job_generations` count
- Breakdown by generation status (`APPROVED`, `REJECTED`, `PENDING`, etc.)
- AI Approval Rate (`APPROVED / total * 100`, or `null` when empty)
- Average quality/confidence score when present on generation records
- Token usage and model breakdown where recorded in `job_generations`
