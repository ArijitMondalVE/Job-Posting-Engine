from collections.abc import AsyncGenerator
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


def build_async_database_config(raw_url: str) -> tuple[str, dict[str, object]]:
    """Normalize a PostgreSQL/NeonDB URL for SQLAlchemy asyncpg and SSL."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url.removeprefix("postgres://")
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")

    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)

    sslmode = query.pop("sslmode", [None])[0]
    query.pop("channel_binding", None)

    connect_args: dict[str, object] = {}
    if sslmode in {"require", "verify-ca", "verify-full"} or (
        parsed.hostname and parsed.hostname.endswith(".neon.tech")
    ):
        connect_args["ssl"] = True
    if parsed.hostname and (
        parsed.hostname.endswith(".neon.tech") or "-pooler" in parsed.hostname
    ):
        connect_args["statement_cache_size"] = 0

    clean_query = urlencode(query, doseq=True)
    clean_url = urlunparse(parsed._replace(query=clean_query))
    return clean_url, connect_args


settings = get_settings()
database_url, database_connect_args = build_async_database_config(settings.DATABASE_URL)

engine_kwargs: dict[str, object] = {
    "echo": settings.DEBUG,
    "pool_pre_ping": True,
    "pool_recycle": 300,
    "connect_args": database_connect_args,
}
if not database_url.startswith("sqlite"):
    engine_kwargs["pool_size"] = settings.DB_POOL_SIZE
    engine_kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
    engine_kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT

engine: AsyncEngine = create_async_engine(database_url, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session per request."""
    async with AsyncSessionLocal() as session:
        yield session


async def check_database_connection() -> None:
    """Execute a lightweight query to verify NeonDB/PostgreSQL connectivity."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
