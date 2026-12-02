# Automation Workflow Analytics

## Endpoint

- `GET /api/v1/analytics/automation`: Requires `analytics.automation.read`.

## Tracked Metrics

- Total workflows (`automation_workflows`) and active workflow count
- Total runs (`automation_runs`) broken down by status (`COMPLETED`, `FAILED`, `RUNNING`, `QUEUED`, `CANCELLED`, etc.)
- Run Success Rate (`COMPLETED / total_runs * 100`, or `null` when zero runs)
- Step run (`automation_step_runs`) totals and failures
- Dead letter (`automation_dead_letters`) unresolved and resolved counts
