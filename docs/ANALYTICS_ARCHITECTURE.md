# Phase 11 — Analytics & Monitoring Architecture

## Overview

Phase 11 introduces server-side operational analytics, real-time system health monitoring, deduplicated operational alerting, and CSV/scheduled reporting for the Automated Company & Indeed Job Posting Engine.

## Backend Modules

- **Models** (`backend/app/models/analytics.py`):
  - `AnalyticsSnapshot`: Periodic or on-demand metric snapshots.
  - `SystemAlert`: Deduplicated operational alerts keyed by `dedup_key` with lifecycle states (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`).
  - `SystemAlertHistory`: Audit trail of alert transitions (`CREATED`, `RE_TRIGGERED`, `ACKNOWLEDGED`, `RESOLVED`).
  - `ScheduledReport`: Recurring report definitions (`DAILY`, `WEEKLY`, `MONTHLY`) with `next_run_at` scheduling.
  - `ReportExecution`: Generated report execution metadata and inline CSV content storage (`PENDING`, `COMPLETED`, `FAILED`).
- **Aggregations** (`backend/app/analytics/aggregations/metrics_service.py`):
  - `AnalyticsMetricsService`: Computes Platform Overview, Company Analytics, Company Comparison, Job & AI Quality Analytics, Publishing & Indeed Sync Analytics, Modification & Remote/Hybrid Eligibility Analytics, and Automation Workflow Analytics directly from authoritative Phase 1–10 database tables.
- **Monitoring** (`backend/app/analytics/monitoring/system_health_service.py`):
  - `SystemHealthService`: Checks PostgreSQL connectivity, Redis connectivity, queue backlog / lease states, and returns honest `HEALTHY`, `DEGRADED`, `UNAVAILABLE`, or `UNKNOWN` statuses.
- **Alerting** (`backend/app/analytics/alerts/alert_service.py`):
  - `AlertService`: Evaluates operational thresholds, deduplicates active alerts by `dedup_key`, and records `SystemAlertHistory` on acknowledgement and resolution.
- **Reporting** (`backend/app/analytics/reports/report_service.py`):
  - `ReportService`: Generates CSV reports (`PLATFORM_OVERVIEW`, `COMPANY_ANALYTICS`, `PUBLISHING_SUMMARY`, `AUTOMATION_RUNS`, `SYSTEM_ALERTS`), enforces `REPORT_MAX_EXPORT_ROWS`, and processes due `ScheduledReport` records.
- **Workers** (`backend/app/workers/analytics_tasks.py`):
  - `evaluate_system_health_task`
  - `evaluate_operational_alerts_task`
  - `process_scheduled_reports_task`

## Frontend Integration

- `frontend/src/types/analytics.ts`: TypeScript interfaces for analytics, monitoring, alerts, and reports.
- `frontend/src/services/analyticsApi.ts`: Axios API client for `/api/v1/analytics/*`, `/api/v1/monitoring/*`, and `/api/v1/reports/*`.
- `frontend/src/pages/AnalyticsPage.tsx`: Multi-tab Analytics & Monitoring Center (`Overview`, `Companies`, `Jobs & Publishing`, `AI & Automation`, `System Health & Alerts`, `Reports`).
