from app.integrations.domains.base import BaseEmailProviderAdapter
from app.integrations.domains.schemas import (
    EmailDomainVerificationResult,
    NormalizedDNSRecord,
    ProviderMetadata,
)


class MockEmailProviderAdapter(BaseEmailProviderAdapter):
    """Domain-level email DNS configuration adapter (mailbox provisioning deferred)."""

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_type="EMAIL",
            code="mock_email",
            name="Business Email DNS Adapter (Mock / Domain-Level)",
            is_live_operational=False,
            requires_credentials=False,
            notes="Configures & verifies MX, SPF, DKIM, and DMARC records. Mailbox creation is deferred.",
        )

    async def create_email_domain(self, domain_name: str) -> dict[str, str]:
        return {"provider_domain_reference": f"email_dom_{domain_name}"}

    async def get_required_dns_records(self, domain_name: str) -> list[NormalizedDNSRecord]:
        return [
            NormalizedDNSRecord(
                record_type="MX",
                record_name=domain_name,
                record_value="mx1.mailprovider.example.com",
                priority=10,
                ttl=3600,
            ),
            NormalizedDNSRecord(
                record_type="TXT",
                record_name=domain_name,
                record_value="v=spf1 include:_spf.mailprovider.example.com ~all",
                ttl=3600,
            ),
            NormalizedDNSRecord(
                record_type="TXT",
                record_name=f"selector1._domainkey.{domain_name}",
                record_value="v=DKIM1; k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A",
                ttl=3600,
            ),
            NormalizedDNSRecord(
                record_type="TXT",
                record_name=f"_dmarc.{domain_name}",
                record_value=f"v=DMARC1; p=none; rua=mailto:dmarc@{domain_name}",
                ttl=3600,
            ),
        ]

    async def verify_email_domain(
        self, domain_name: str, existing_records: list[NormalizedDNSRecord]
    ) -> EmailDomainVerificationResult:
        mx_ok = any(
            r.record_type == "MX"
            and r.record_name == domain_name
            and "mailprovider.example.com" in r.record_value
            for r in existing_records
        )
        spf_ok = any(
            r.record_type == "TXT"
            and r.record_name == domain_name
            and "v=spf1" in r.record_value
            and "include:_spf.mailprovider.example.com" in r.record_value
            for r in existing_records
        )
        dkim_ok = any(
            r.record_type == "TXT"
            and r.record_name == f"selector1._domainkey.{domain_name}"
            and "v=DKIM1" in r.record_value
            for r in existing_records
        )
        dmarc_ok = any(
            r.record_type == "TXT"
            and r.record_name == f"_dmarc.{domain_name}"
            and "v=DMARC1" in r.record_value
            for r in existing_records
        )
        return EmailDomainVerificationResult(
            provider_domain_reference=f"email_dom_{domain_name}",
            verified=mx_ok and spf_ok and dkim_ok and dmarc_ok,
            mx_verified=mx_ok,
            spf_verified=spf_ok,
            dkim_verified=dkim_ok,
            dmarc_verified=dmarc_ok,
        )
