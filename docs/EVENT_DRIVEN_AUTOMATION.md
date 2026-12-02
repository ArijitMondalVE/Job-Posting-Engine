# Event-Driven Automation & Scheduling (Phase 10)

## Transactional Outbox
- `record_outbox_event()` writes `WorkflowEvent` and `OutboxEvent` inside the same database transaction as business state changes, keyed by unique `idempotency_key`.
- `dispatch_pending_outbox_events()` (`orchestration_events` Celery queue) marks dispatched events and updates `WorkflowEvent.processing_status = "PROCESSED"`.

## Database-Backed Scheduling
- `WorkflowSchedule` stores `ONE_TIME`, `RECURRING` (validated 5-field cron or `interval_seconds >= 60`), and `EVENT` schedules in UTC with user display timezone metadata.
- `dispatch_due_schedules()` (`orchestration_scheduled` Celery queue) uses deterministic occurrence idempotency keys (`sched-{id}-{next_run_at}`) to prevent duplicate runs.
