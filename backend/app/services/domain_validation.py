import ipaddress
import re

from fastapi import status

from app.core.exceptions import AppException

_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_RESERVED_TLDS = {"localhost", "local", "internal", "invalid", "example", "test"}


def normalize_and_validate_domain(raw_domain: str) -> str:
    """Normalize an internationalized or ASCII domain name to Punycode and validate it."""
    candidate = raw_domain.strip().lower().rstrip(".")
    if not candidate:
        raise AppException("Domain name cannot be empty", status_code=status.HTTP_400_BAD_REQUEST)
    if "*" in candidate or "/" in candidate or " " in candidate:
        raise AppException("Invalid characters in domain name", status_code=status.HTTP_400_BAD_REQUEST)

    try:
        ipaddress.ip_address(candidate)
        raise AppException("IP addresses are not valid domain names", status_code=status.HTTP_400_BAD_REQUEST)
    except ValueError:
        pass

    try:
        ascii_domain = candidate.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise AppException("Invalid internationalized domain name", status_code=status.HTTP_400_BAD_REQUEST) from exc

    if len(ascii_domain) > 253 or "." not in ascii_domain:
        raise AppException("Invalid domain name format", status_code=status.HTTP_400_BAD_REQUEST)

    labels = ascii_domain.split(".")
    if labels[-1] in _RESERVED_TLDS:
        raise AppException(
            f"Reserved or non-public TLD '.{labels[-1]}' is not allowed",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if any(not _LABEL_RE.match(label) for label in labels):
        raise AppException("Invalid DNS label in domain name", status_code=status.HTTP_400_BAD_REQUEST)

    return ascii_domain
