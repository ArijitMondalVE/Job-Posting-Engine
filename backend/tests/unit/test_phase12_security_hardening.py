"""Phase 12 unit tests for production fail-closed config, log redaction, and rate limiting."""

import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.core.logging import redact_sensitive
from app.core.security_middleware import InMemorySlidingWindowLimiter


def test_production_config_fails_closed_on_insecure_defaults() -> None:
    insecure = Settings(ENVIRONMENT="production")
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        insecure.validate_production_safety()

    valid_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="prod-super-strong-secret-key-value",
        JWT_SECRET_KEY="prod-super-strong-jwt-secret-key-at-least-32-chars",
        COOKIE_SECURE=True,
        INDEED_PRODUCTION_PUBLISHING_ENABLED=False,
    )
    valid_prod.validate_production_safety()


def test_production_config_blocks_mock_publishing_when_live_enabled() -> None:
    bad_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="prod-super-strong-secret-key-value",
        JWT_SECRET_KEY="prod-super-strong-jwt-secret-key-at-least-32-chars",
        COOKIE_SECURE=True,
        INDEED_PRODUCTION_PUBLISHING_ENABLED=True,
        PUBLISHING_PROVIDER="mock",
    )
    with pytest.raises(ValueError, match="PUBLISHING_PROVIDER cannot be 'mock'"):
        bad_prod.validate_production_safety()


def test_log_redaction_strips_tokens_and_db_passwords() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.xyz "
        "db=postgresql+asyncpg://admin:SuperSecretPass99@db.neon.tech/prod "
        'api_key="sk-live-123456"'
    )
    redacted = redact_sensitive(raw)
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "SuperSecretPass99" not in redacted
    assert "sk-live-123456" not in redacted
    assert "[REDACTED]" in redacted


def test_sliding_window_rate_limiter_blocks_excess_requests() -> None:
    limiter = InMemorySlidingWindowLimiter()
    limiter.check("127.0.0.1:/api/v1/auth/login", max_requests=2, window_seconds=60)
    limiter.check("127.0.0.1:/api/v1/auth/login", max_requests=2, window_seconds=60)
    with pytest.raises(HTTPException) as exc_info:
        limiter.check("127.0.0.1:/api/v1/auth/login", max_requests=2, window_seconds=60)
    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_turnstile_verification_respects_enabled_flag() -> None:
    from app.core.exceptions import AppException
    from app.core.turnstile import verify_turnstile_token

    disabled = Settings(TURNSTILE_ENABLED=False)
    await verify_turnstile_token(None, remote_ip="127.0.0.1", settings=disabled)

    enabled_missing = Settings(TURNSTILE_ENABLED=True, TURNSTILE_SECRET_KEY="sec-key")
    with pytest.raises(AppException) as exc_info:
        await verify_turnstile_token("", remote_ip="127.0.0.1", settings=enabled_missing)
    assert exc_info.value.status_code == 400
