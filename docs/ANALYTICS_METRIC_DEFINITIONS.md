# Analytics Metric Definitions & Denominator Rules

## Authoritative Data Integrity Rules

1. **No Invented Metrics**: All metrics are aggregated directly from authoritative Phase 1–10 tables (`companies`, `jobs`, `job_generations`, `publishing_requests`, `publishing_attempts`, `publishing_sync_events`, `job_modification_requests`, `automation_workflows`, `automation_runs`, `automation_step_runs`, `automation_dead_letters`).
2. **No Synthetic Indeed Engagement**: Indeed impressions, clicks, and applications are not fabricated when no live Indeed analytics integration is connected.
3. **Honest Publishing Counts**: `PUBLISH_STATUS_UNKNOWN` and `PENDING` publishing requests are never counted as confirmed published jobs (`PUBLISHED` only).

## Key Metric Formulas

- **Publishing Success Rate**:
  $$\text{Success Rate (\%)} = \frac{\text{PUBLISHED}}{\text{PUBLISHED} + \text{FAILED}} \times 100$$
  Returns `null` when `PUBLISHED + FAILED == 0` (to avoid dividing by zero or counting pending/unknown outcomes).
- **AI Approval Rate**:
  $$\text{AI Approval Rate (\%)} = \frac{\text{APPROVED}}{\text{Total Generations}} \times 100$$
  Returns `null` when there are no generation records.
- **Automation Run Success Rate**:
  $$\text{Run Success Rate (\%)} = \frac{\text{COMPLETED}}{\text{Total Runs}} \times 100$$
  Returns `null` when there are no runs.
- **Remote / Hybrid Eligibility**:
  Derived strictly from authoritative `jobs.remote_eligible` and `jobs.hybrid_eligible` flags and `job_modification_requests` records.
