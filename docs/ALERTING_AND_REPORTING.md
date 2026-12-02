# Operational Alerting & CSV Reporting

## Operational Alerting

- **Endpoints**:
  - `GET /api/v1/monitoring/alerts` (`analytics.alerts.read`)
  - `POST /api/v1/monitoring/alerts/evaluate` (`analytics.alerts.manage`)
  - `POST /api/v1/monitoring/alerts/{alert_id}/acknowledge` (`analytics.alerts.manage`)
  - `POST /api/v1/monitoring/alerts/{alert_id}/resolve` (`analytics.alerts.manage`)
- **Deduplication**: Active alerts are deduplicated by `dedup_key`. Re-triggering an existing `OPEN` or `ACKNOWLEDGED` alert increments `occurrence_count` and appends a `RE_TRIGGERED` entry to `SystemAlertHistory` instead of creating duplicate rows.

## CSV Reporting & Scheduled Reports

- **Endpoints**:
  - `GET /api/v1/reports` (`analytics.reports.read`)
  - `POST /api/v1/reports/generate` (`analytics.reports.create`)
  - `GET /api/v1/reports/{execution_id}/download` (`analytics.reports.export`)
  - `GET /api/v1/reports/schedules` (`analytics.reports.read`)
  - `POST /api/v1/reports/schedules` (`analytics.reports.schedule`)
- **Supported Report Types**:
  - `PLATFORM_OVERVIEW`
  - `COMPANY_ANALYTICS`
  - `PUBLISHING_SUMMARY`
  - `AUTOMATION_RUNS`
  - `SYSTEM_ALERTS`
- **Row Cap**: Enforces `REPORT_MAX_EXPORT_ROWS` when exporting CSV rows.
- **Celery Tasks**: `evaluate_operational_alerts_task` and `process_scheduled_reports_task`.
