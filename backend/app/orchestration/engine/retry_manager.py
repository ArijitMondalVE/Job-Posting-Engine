"""Retry classification, backoff calculation, and ambiguous-outcome protection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

RETRYABLE_ERROR_CODES = {
    "network_timeout",
    "rate_limited",
    "temporary_unavailable",
    "redis_unavailable",
    "db_transient_error",
    "transient_failure",
}

NON_RETRYABLE_ERROR_CODES = {
    "authorization_revoked",
    "company_suspended",
    "company_opted_out",
    "permission_denied",
    "invalid_job_data",
    "unsupported_configuration",
    "permanent_auth_failure",
    "eligibility_failed",
    "production_publishing_disabled",
}

AMBIGUOUS_ERROR_CODES = {
    "unknown_outcome",
    "graphql_timeout",
    "dns_timeout_unknown",
}


def classify_step_error(error_code: str, retry_policy: dict[str, Any] | None = None) -> str:
    """Classify an error as AMBIGUOUS, RETRYABLE, or PERMANENT."""
    if error_code in AMBIGUOUS_ERROR_CODES:
        return "AMBIGUOUS"
    if error_code in NON_RETRYABLE_ERROR_CODES:
        return "PERMANENT"

    policy = retry_policy or {}
    strategy = str(policy.get("strategy", "EXPONENTIAL_BACKOFF")).upper()
    if strategy == "NO_RETRY":
        return "PERMANENT"

    custom_retryable = set(policy.get("retryable_error_codes") or [])
    if error_code in RETRYABLE_ERROR_CODES or error_code in custom_retryable:
        return "RETRYABLE"
    return "PERMANENT"


def compute_next_retry_at(
    attempt_count: int, retry_policy: dict[str, Any] | None = None
) -> datetime:
    """Compute next retry timestamp using FIXED_DELAY or EXPONENTIAL_BACKOFF."""
    policy = retry_policy or {}
    strategy = str(policy.get("strategy", "EXPONENTIAL_BACKOFF")).upper()
    initial_delay = int(policy.get("initial_delay_seconds", 10))
    max_delay = int(policy.get("max_delay_seconds", 300))
    multiplier = float(policy.get("backoff_multiplier", 2.0))

    if strategy == "FIXED_DELAY":
        delay = initial_delay
    else:
        delay = int(initial_delay * (multiplier ** max(0, attempt_count - 1)))

    bounded_delay = min(max_delay, max(1, delay))
    return datetime.now(UTC) + timedelta(seconds=bounded_delay)
