"""Real dependency health checks (DB, Redis, Celery/orchestration queues)."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.orchestration import OutboxEvent, WorkflowExecution


async def check_database_health(db: AsyncSession) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {"status": "HEALTHY", "latency_ms": latency_ms}
    except (SQLAlchemyError, OSError, TimeoutError):
        return {"status": "UNAVAILABLE", "latency_ms": None}


async def check_redis_health() -> dict[str, Any]:
    settings = get_settings()
    start = time.perf_counter()
    try:
        client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1.5)
        try:
            await client.ping()
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            return {"status": "HEALTHY", "latency_ms": latency_ms}
        finally:
            await client.aclose()
    except (RedisError, OSError, TimeoutError):
        return {"status": "UNAVAILABLE", "latency_ms": None}


async def evaluate_system_health(db: AsyncSession) -> dict[str, Any]:
    """Evaluate API, database, Redis, and orchestration queue/lease health."""
    settings = get_settings()
    db_health = await check_database_health(db)
    redis_health = await check_redis_health()

    now = datetime.now(UTC)
    expired_leases = 0
    pending_outbox = 0
    if db_health["status"] == "HEALTHY":
        expired_leases = int(
            (
                await db.execute(
                    select(func.count(WorkflowExecution.id)).where(
                        WorkflowExecution.status == "RUNNING",
                        WorkflowExecution.worker_lease_expires_at.is_not(None),
                        WorkflowExecution.worker_lease_expires_at < now,
                    )
                )
            ).scalar_one()
        )
        pending_outbox = int(
            (
                await db.execute(
                    select(func.count(OutboxEvent.id)).where(
                        OutboxEvent.status == "PENDING"
                    )
                )
            ).scalar_one()
        )

    queue_status = "HEALTHY"
    if pending_outbox >= settings.MONITORING_QUEUE_BACKLOG_CRITICAL_THRESHOLD:
        queue_status = "UNAVAILABLE"
    elif pending_outbox >= settings.MONITORING_QUEUE_BACKLOG_WARNING_THRESHOLD or expired_leases > 0:
        queue_status = "DEGRADED"

    overall = "HEALTHY"
    if db_health["status"] == "UNAVAILABLE":
        overall = "UNAVAILABLE"
    elif redis_health["status"] == "UNAVAILABLE" or queue_status != "HEALTHY":
        overall = "DEGRADED"

    return {
        "overall_status": overall,
        "api": {"status": "HEALTHY"},
        "database": db_health,
        "redis": redis_health,
        "queues": {
            "status": queue_status,
            "pending_outbox_events": pending_outbox,
            "expired_worker_leases": expired_leases,
        },
        "checked_at": now.isoformat(),
    }
