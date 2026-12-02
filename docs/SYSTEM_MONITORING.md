# System Health Monitoring

## Endpoint

- `GET /api/v1/monitoring/health`: Requires `analytics.system.read`.

## Monitored Subsystems

`SystemHealthService` inspects each subsystem independently and assigns one of:
- `HEALTHY`
- `DEGRADED`
- `UNAVAILABLE`
- `UNKNOWN`

Subsystems checked:
1. **Database (`database`)**: Executes `SELECT 1` against the configured SQLAlchemy async session.
2. **Redis (`redis`)**: Pings Redis when configured; reports `UNAVAILABLE` or `UNKNOWN` if unreachable or unconfigured rather than fabricating a healthy status.
3. **Queue & Leases (`queue`)**: Evaluates queued/running automation and publishing backlogs against `MONITORING_QUEUE_BACKLOG_WARNING_THRESHOLD` and `MONITORING_QUEUE_BACKLOG_CRITICAL_THRESHOLD`.

## Background Task

`evaluate_system_health_task` runs on schedule in Celery to evaluate subsystem health periodically.
