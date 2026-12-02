import hashlib
import hmac
import re
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

_MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
}


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "document.bin"


def validate_file_content(*, content: bytes, mime_type: str) -> str:
    """Validate file size, MIME type, magic-byte signature, and return SHA-256 hex digest."""
    if not content:
        raise AppException("Uploaded file is empty", status_code=status.HTTP_400_BAD_REQUEST)
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise AppException(
            "Uploaded file exceeds 10 MB limit",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    normalized_mime = mime_type.strip().lower()
    if normalized_mime not in ALLOWED_MIME_TYPES:
        raise AppException(
            f"Unsupported document MIME type: {mime_type}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    signatures = _MAGIC_SIGNATURES[normalized_mime]
    if not any(content.startswith(sig) for sig in signatures):
        raise AppException(
            "File content does not match declared MIME type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return hashlib.sha256(content).hexdigest()


class PrivateStorageAdapter(ABC):
    """Abstract private document storage interface."""

    @abstractmethod
    def save_file(self, *, company_id: uuid.UUID, filename: str, content: bytes) -> str:
        """Persist bytes privately and return an opaque storage key."""

    @abstractmethod
    def read_file(self, storage_key: str) -> bytes:
        """Read bytes for a stored key."""

    @abstractmethod
    def generate_signed_token(
        self, *, document_id: uuid.UUID, storage_key: str, ttl_seconds: int = 300
    ) -> tuple[str, int]:
        """Return (hmac_token, expires_unix_ts)."""

    @abstractmethod
    def verify_signed_token(
        self, *, document_id: uuid.UUID, storage_key: str, token: str, expires: int
    ) -> bool:
        """Verify HMAC signature and expiry."""


class LocalPrivateStorageAdapter(PrivateStorageAdapter):
    """Local private filesystem storage outside any public web directory."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = base_dir or (
            Path(__file__).resolve().parents[2] / ".private_storage"
        )

    def _resolve_safe_path(self, storage_key: str) -> Path:
        candidate = (self._base_dir / storage_key).resolve()
        base_resolved = self._base_dir.resolve()
        if not str(candidate).startswith(str(base_resolved)):
            raise AppException("Invalid storage path", status_code=status.HTTP_400_BAD_REQUEST)
        return candidate

    def save_file(self, *, company_id: uuid.UUID, filename: str, content: bytes) -> str:
        safe_name = sanitize_filename(filename)
        storage_key = f"{company_id}/{uuid.uuid4()}_{safe_name}"
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return storage_key

    def read_file(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.exists():
            raise AppException("Stored document not found", status_code=status.HTTP_404_NOT_FOUND)
        return target.read_bytes()

    def generate_signed_token(
        self, *, document_id: uuid.UUID, storage_key: str, ttl_seconds: int = 300
    ) -> tuple[str, int]:
        expires = int(time.time()) + ttl_seconds
        secret = get_settings().SECRET_KEY.encode("utf-8")
        msg = f"{document_id}:{storage_key}:{expires}".encode()
        sig = hmac.new(secret, msg, hashlib.sha256).hexdigest()
        return sig, expires

    def verify_signed_token(
        self, *, document_id: uuid.UUID, storage_key: str, token: str, expires: int
    ) -> bool:
        if int(time.time()) > expires:
            return False
        secret = get_settings().SECRET_KEY.encode("utf-8")
        msg = f"{document_id}:{storage_key}:{expires}".encode()
        expected = hmac.new(secret, msg, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, token)


private_storage = LocalPrivateStorageAdapter()
