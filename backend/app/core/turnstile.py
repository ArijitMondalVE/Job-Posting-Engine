"""Cloudflare Turnstile CAPTCHA verification helper."""

from __future__ import annotations

import httpx
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppException

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile_token(
    token: str | None,
    *,
    remote_ip: str | None,
    settings: Settings,
) -> None:
    """Verify a Cloudflare Turnstile token when TURNSTILE_ENABLED is true."""
    if not settings.TURNSTILE_ENABLED:
        return
    if not token or not token.strip():
        raise AppException(
            "CAPTCHA verification is required.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not settings.TURNSTILE_SECRET_KEY:
        raise AppException(
            "CAPTCHA verification is misconfigured on the server.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    payload: dict[str, str] = {
        "secret": settings.TURNSTILE_SECRET_KEY,
        "response": token.strip(),
    }
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(TURNSTILE_VERIFY_URL, data=payload)
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AppException(
            "CAPTCHA verification service unavailable.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    if not data.get("success"):
        raise AppException(
            "CAPTCHA verification failed. Please try again.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
