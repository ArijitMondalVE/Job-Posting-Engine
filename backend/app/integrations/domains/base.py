from abc import ABC, abstractmethod

from app.integrations.domains.schemas import (
    EmailDomainVerificationResult,
    NormalizedDNSRecord,
    ProviderMetadata,
    RegistrarDomainInfo,
)


class BaseRegistrarAdapter(ABC):
    """Abstract interface for domain registrar integrations."""

    @abstractmethod
    async def check_domain_availability(self, domain_name: str) -> dict[str, object]:
        """Check availability without purchasing."""

    @abstractmethod
    async def get_domain_details(self, domain_name: str) -> RegistrarDomainInfo:
        """Fetch registrar registration status and expiry metadata."""

    @abstractmethod
    def get_provider_metadata(self) -> ProviderMetadata:
        """Return registrar metadata."""


class BaseDNSProviderAdapter(ABC):
    """Abstract interface for DNS provider integrations."""

    @abstractmethod
    async def connect_account(self, credential_reference: str) -> dict[str, object]:
        """Validate provider connectivity without exposing secrets."""

    @abstractmethod
    async def list_zones(self, domain_name: str, credential_reference: str) -> list[dict[str, str]]:
        """List matching DNS zones for a domain."""

    @abstractmethod
    async def list_records(
        self, zone_id: str, credential_reference: str
    ) -> list[NormalizedDNSRecord]:
        """Retrieve current DNS records in the zone."""

    @abstractmethod
    async def create_record(
        self, zone_id: str, record: NormalizedDNSRecord, credential_reference: str
    ) -> NormalizedDNSRecord:
        """Create a DNS record."""

    @abstractmethod
    async def update_record(
        self,
        zone_id: str,
        provider_record_id: str,
        record: NormalizedDNSRecord,
        credential_reference: str,
    ) -> NormalizedDNSRecord:
        """Update an existing DNS record."""

    @abstractmethod
    async def delete_record(
        self, zone_id: str, provider_record_id: str, credential_reference: str
    ) -> None:
        """Delete a DNS record."""

    @abstractmethod
    async def verify_record(
        self,
        zone_id: str,
        record_type: str,
        record_name: str,
        expected_value: str,
        credential_reference: str,
    ) -> bool:
        """Verify record presence at the authoritative provider."""

    @abstractmethod
    def get_provider_metadata(self) -> ProviderMetadata:
        """Return DNS provider metadata."""


class BaseEmailProviderAdapter(ABC):
    """Abstract interface for domain-level business email configuration."""

    @abstractmethod
    async def create_email_domain(self, domain_name: str) -> dict[str, str]:
        """Register domain intent at the email provider (does not create mailboxes)."""

    @abstractmethod
    async def get_required_dns_records(self, domain_name: str) -> list[NormalizedDNSRecord]:
        """Return required MX, SPF, DKIM, DMARC, and verification TXT records."""

    @abstractmethod
    async def verify_email_domain(
        self, domain_name: str, existing_records: list[NormalizedDNSRecord]
    ) -> EmailDomainVerificationResult:
        """Verify domain-level email DNS records against provider requirements."""

    @abstractmethod
    def get_provider_metadata(self) -> ProviderMetadata:
        """Return email provider metadata."""
