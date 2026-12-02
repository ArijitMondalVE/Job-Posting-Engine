import hashlib
import json
import logging
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class CacheService:
    """Selective Redis cache with explicit keys, TTLs, and graceful fallback."""

    REGISTRY_SOURCES_TTL = 300
    SEARCH_TTL = 120
    DETAIL_TTL = 120

    def __init__(self, redis_url: str | None = None) -> None:
        self._redis_url = redis_url or get_settings().REDIS_URL

    @staticmethod
    def registry_sources_key() -> str:
        return "registry_sources:active"

    @staticmethod
    def company_search_key(
        *,
        scope: str,
        country_code: str,
        source_code: str,
        query: str,
        page: int,
        page_size: int,
    ) -> str:
        digest = hashlib.sha256(
            f"{country_code.upper()}:{source_code.lower()}:{query.strip().lower()}:{page}:{page_size}".encode()
        ).hexdigest()[:24]
        return f"company:search:{scope}:{digest}"

    @staticmethod
    def company_detail_key(*, scope: str, company_id: str) -> str:
        return f"company:detail:{scope}:{company_id}"

    async def get_json(self, key: str) -> Any | None:
        client = aioredis.from_url(self._redis_url, socket_connect_timeout=1)
        try:
            raw = await client.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Redis cache get skipped for %s: %s", key, exc)
            return None
        finally:
            await client.aclose()

    async def set_json(self, key: str, value: Any, *, ttl_seconds: int) -> None:
        client = aioredis.from_url(self._redis_url, socket_connect_timeout=1)
        try:
            await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Redis cache set skipped for %s: %s", key, exc)
        finally:
            await client.aclose()

    async def invalidate_company_caches(self, company_id: str | None = None) -> None:
        client = aioredis.from_url(self._redis_url, socket_connect_timeout=1)
        try:
            patterns = ["company:search:*"]
            if company_id:
                patterns.append(f"company:detail:*:{company_id}")
            else:
                patterns.append("company:detail:*")
            for pattern in patterns:
                keys = [k async for k in client.scan_iter(match=pattern, count=100)]
                if keys:
                    await client.delete(*keys)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Redis cache invalidation skipped: %s", exc)
        finally:
            await client.aclose()


cache_service = CacheService()
