from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ProviderMetadata(BaseModel):
    provider_type: str
    code: str
    name: str
    is_live_operational: bool
    requires_credentials: bool
    supported_record_types: list[str] = Field(default_factory=list)
    notes: str = ""


class NormalizedDNSRecord(BaseModel):
    provider_record_id: str | None = None
    record_type: str
    record_name: str
    record_value: str
    priority: int | None = None
    ttl: int = 3600
    proxied: bool = False


class RegistrarDomainInfo(BaseModel):
    domain_name: str
    registrar_reference: str
    status: str
    registered_at: datetime | None = None
    expires_at: datetime | None = None


class EmailDomainVerificationResult(BaseModel):
    provider_domain_reference: str
    verified: bool
    mx_verified: bool
    spf_verified: bool
    dkim_verified: bool
    dmarc_verified: bool
    details: dict[str, Any] = Field(default_factory=dict)
