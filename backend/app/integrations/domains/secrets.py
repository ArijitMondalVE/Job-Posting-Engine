import uuid
from abc import ABC, abstractmethod


class SecretsManagerAdapter(ABC):
    """Abstract secrets manager storing opaque references rather than DB plaintext."""

    @abstractmethod
    def store_secret(self, *, scope: str, raw_secret: str) -> str:
        """Store a secret out-of-band and return an opaque credential reference."""

    @abstractmethod
    def resolve_secret(self, credential_reference: str) -> str | None:
        """Resolve an opaque reference server-side."""

    @abstractmethod
    def revoke_secret(self, credential_reference: str) -> None:
        """Revoke/delete a stored secret reference."""


class DevSecretsManagerAdapter(SecretsManagerAdapter):
    """
    Development in-memory secrets adapter.

    In production, replace with AWS Secrets Manager, GCP Secret Manager, or HashiCorp Vault.
    """

    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    def store_secret(self, *, scope: str, raw_secret: str) -> str:
        ref = f"sec_{scope}_{uuid.uuid4().hex}"
        self._store[ref] = raw_secret
        return ref

    def resolve_secret(self, credential_reference: str) -> str | None:
        return self._store.get(credential_reference)

    def revoke_secret(self, credential_reference: str) -> None:
        self._store.pop(credential_reference, None)


secrets_manager = DevSecretsManagerAdapter()
