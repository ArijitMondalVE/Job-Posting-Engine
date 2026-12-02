import logging
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.database.session import check_database_connection
from app.schemas.health import DependencyHealthStatus, HealthStatus

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthStatus, summary="Application health check")
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthStatus:
    """Return basic application health and metadata."""
    return HealthStatus(
        status="ok",
        service="automated-job-engine-api",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
    )


@router.get(
    "/database",
    response_model=DependencyHealthStatus,
    summary="PostgreSQL connectivity check",
)
async def database_health_check(response: Response) -> DependencyHealthStatus:
    """Verify live PostgreSQL connectivity via SELECT 1."""
    try:
        await check_database_connection()
        return DependencyHealthStatus(status="ok", dependency="postgresql")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Database health check failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DependencyHealthStatus(
            status="unavailable",
            dependency="postgresql",
            detail="Database unavailable",
        )


@router.get(
    "/redis",
    response_model=DependencyHealthStatus,
    summary="Redis connectivity check",
)
async def redis_health_check(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DependencyHealthStatus:
    """Verify live Redis connectivity via PING."""
    client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
    try:
        await client.ping()
        return DependencyHealthStatus(status="ok", dependency="redis")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis health check failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return DependencyHealthStatus(
            status="unavailable",
            dependency="redis",
            detail="Redis unavailable",
        )
    finally:
        await client.aclose()
