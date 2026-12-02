import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

_request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r"(postgres(?:ql)?(?:\+asyncpg)?://[^:\s]+:)([^@\s]+)(@)",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]\3",
    ),
    (
        re.compile(
            r'(["\']?(?:password|secret|token|api_key|client_secret|authorization)["\']?\s*[:=]\s*["\']?)([^"\'\s,}]+)',
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
)


def set_request_id(request_id: str | None) -> None:
    """Bind correlation request_id to the current async context."""
    _request_id_var.set(request_id)


def get_request_id() -> str | None:
    """Return the current correlation request_id if set."""
    return _request_id_var.get()


def redact_sensitive(text: str) -> str:
    """Redact credentials, bearer tokens, and database passwords from log text."""
    result = text
    for pattern, replacement in _REDACTION_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class StructuredFormatter(logging.Formatter):
    """JSON structured log formatter with correlation IDs and secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, str] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        req_id = get_request_id()
        if req_id:
            payload["request_id"] = req_id
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level.upper())
