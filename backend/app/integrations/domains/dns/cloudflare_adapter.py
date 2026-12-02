import uuid

import httpx

from app.integrations.domains.base import BaseDNSProviderAdapter
from app.integrations.domains.exceptions import DomainProviderError
from app.integrations.domains.schemas import NormalizedDNSRecord, ProviderMetadata
from app.integrations.domains.secrets import secrets_manager


class CloudflareDNSAdapter(BaseDNSProviderAdapter):
    """Official Cloudflare v4 DNS API adapter using least-privilege API tokens."""

    def __init__(
        self,
        *,
        base_url: str = "https://api.cloudflare.com/client/v4",
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._transport = transport

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_type="DNS",
            code="cloudflare",
            name="Cloudflare DNS",
            is_live_operational=True,
            requires_credentials=True,
            supported_record_types=["A", "AAAA", "CNAME", "MX", "TXT", "NS", "SRV", "CAA"],
            notes="Requires a scoped Zone:DNS:Edit API token.",
        )

    def _resolve_token(self, credential_reference: str) -> str:
        token = secrets_manager.resolve_secret(credential_reference)
        if not token:
            raise DomainProviderError(
                "Cloudflare credential reference could not be resolved",
                code="missing_credentials",
                status_code=503,
                retryable=False,
            )
        return token

    async def _request(
        self,
        method: str,
        path: str,
        credential_reference: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
    ) -> dict:
        token = self._resolve_token(credential_reference)
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, transport=self._transport
        ) as client:
            try:
                res = await client.request(
                    method, path, params=params, json=json_body, headers=headers
                )
            except httpx.TimeoutException as exc:
                raise DomainProviderError(
                    "Cloudflare API timed out", code="timeout", status_code=504, retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise DomainProviderError(
                    "Cloudflare connection error",
                    code="connection_error",
                    status_code=502,
                    retryable=True,
                ) from exc

        if res.status_code == 429:
            raise DomainProviderError(
                "Cloudflare rate limit exceeded",
                code="rate_limited",
                status_code=429,
                retryable=True,
            )
        if res.status_code >= 500:
            raise DomainProviderError(
                f"Cloudflare server error ({res.status_code})",
                code="provider_unavailable",
                status_code=502,
                retryable=True,
            )
        if res.status_code in {401, 403}:
            raise DomainProviderError(
                "Cloudflare authentication/permission denied",
                code="unauthorized",
                status_code=res.status_code,
                retryable=False,
            )
        if res.status_code >= 400:
            raise DomainProviderError(
                f"Cloudflare request failed ({res.status_code})",
                code="bad_request",
                status_code=res.status_code,
                retryable=False,
            )
        return res.json()

    async def connect_account(self, credential_reference: str) -> dict[str, object]:
        data = await self._request("GET", "/user/tokens/verify", credential_reference)
        return {"connected": bool(data.get("success", True))}

    async def list_zones(self, domain_name: str, credential_reference: str) -> list[dict[str, str]]:
        data = await self._request(
            "GET", "/zones", credential_reference, params={"name": domain_name}
        )
        return [
            {"id": str(z["id"]), "name": str(z["name"])} for z in data.get("result", [])
        ]

    async def list_records(
        self, zone_id: str, credential_reference: str
    ) -> list[NormalizedDNSRecord]:
        data = await self._request("GET", f"/zones/{zone_id}/dns_records", credential_reference)
        return [
            NormalizedDNSRecord(
                provider_record_id=str(r["id"]),
                record_type=str(r["type"]).upper(),
                record_name=str(r["name"]).lower(),
                record_value=str(r["content"]),
                priority=r.get("priority"),
                ttl=int(r.get("ttl") or 3600),
                proxied=bool(r.get("proxied", False)),
            )
            for r in data.get("result", [])
        ]

    async def create_record(
        self, zone_id: str, record: NormalizedDNSRecord, credential_reference: str
    ) -> NormalizedDNSRecord:
        payload: dict[str, object] = {
            "type": record.record_type,
            "name": record.record_name,
            "content": record.record_value,
            "ttl": record.ttl,
            "proxied": record.proxied,
        }
        if record.priority is not None:
            payload["priority"] = record.priority
        data = await self._request(
            "POST", f"/zones/{zone_id}/dns_records", credential_reference, json_body=payload
        )
        res = data.get("result", {})
        return record.model_copy(update={"provider_record_id": str(res.get("id", ""))})

    async def update_record(
        self,
        zone_id: str,
        provider_record_id: str,
        record: NormalizedDNSRecord,
        credential_reference: str,
    ) -> NormalizedDNSRecord:
        payload: dict[str, object] = {
            "type": record.record_type,
            "name": record.record_name,
            "content": record.record_value,
            "ttl": record.ttl,
            "proxied": record.proxied,
        }
        if record.priority is not None:
            payload["priority"] = record.priority
        await self._request(
            "PUT",
            f"/zones/{zone_id}/dns_records/{provider_record_id}",
            credential_reference,
            json_body=payload,
        )
        return record.model_copy(update={"provider_record_id": provider_record_id})

    async def delete_record(
        self, zone_id: str, provider_record_id: str, credential_reference: str
    ) -> None:
        await self._request(
            "DELETE", f"/zones/{zone_id}/dns_records/{provider_record_id}", credential_reference
        )

    async def verify_record(
        self,
        zone_id: str,
        record_type: str,
        record_name: str,
        expected_value: str,
        credential_reference: str,
    ) -> bool:
        records = await self.list_records(zone_id, credential_reference)
        return any(
            r.record_type == record_type.upper()
            and r.record_name == record_name.lower()
            and expected_value in r.record_value
            for r in records
        )


class MockDNSProviderAdapter(BaseDNSProviderAdapter):
    """In-memory mock DNS provider for offline development and automated tests."""

    def __init__(self) -> None:
        self._zones: dict[str, list[NormalizedDNSRecord]] = {}

    def seed_zone(self, zone_id: str, records: list[NormalizedDNSRecord]) -> None:
        self._zones[zone_id] = list(records)

    def get_provider_metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_type="DNS",
            code="mock_dns",
            name="Mock DNS Provider (Test / Local Dev)",
            is_live_operational=False,
            requires_credentials=False,
            supported_record_types=["A", "AAAA", "CNAME", "MX", "TXT", "NS", "SRV", "CAA"],
            notes="In-memory mock DNS provider; does not modify real public DNS.",
        )

    async def connect_account(self, credential_reference: str) -> dict[str, object]:
        return {"connected": True, "mock": True}

    async def list_zones(self, domain_name: str, credential_reference: str) -> list[dict[str, str]]:
        zone_id = f"zone_{domain_name}"
        if zone_id not in self._zones:
            self._zones[zone_id] = [
                NormalizedDNSRecord(
                    provider_record_id=f"rec_{uuid.uuid4().hex[:8]}",
                    record_type="A",
                    record_name=domain_name,
                    record_value="93.184.216.34",
                    ttl=3600,
                ),
            ]
        return [{"id": zone_id, "name": domain_name}]

    async def list_records(
        self, zone_id: str, credential_reference: str
    ) -> list[NormalizedDNSRecord]:
        return list(self._zones.get(zone_id, []))

    async def create_record(
        self, zone_id: str, record: NormalizedDNSRecord, credential_reference: str
    ) -> NormalizedDNSRecord:
        created = record.model_copy(update={"provider_record_id": f"rec_{uuid.uuid4().hex[:8]}"})
        self._zones.setdefault(zone_id, []).append(created)
        return created

    async def update_record(
        self,
        zone_id: str,
        provider_record_id: str,
        record: NormalizedDNSRecord,
        credential_reference: str,
    ) -> NormalizedDNSRecord:
        records = self._zones.setdefault(zone_id, [])
        for idx, existing in enumerate(records):
            if existing.provider_record_id == provider_record_id:
                updated = record.model_copy(update={"provider_record_id": provider_record_id})
                records[idx] = updated
                return updated
        raise DomainProviderError("Record not found", code="not_found", status_code=404)

    async def delete_record(
        self, zone_id: str, provider_record_id: str, credential_reference: str
    ) -> None:
        records = self._zones.get(zone_id, [])
        self._zones[zone_id] = [r for r in records if r.provider_record_id != provider_record_id]

    async def verify_record(
        self,
        zone_id: str,
        record_type: str,
        record_name: str,
        expected_value: str,
        credential_reference: str,
    ) -> bool:
        return any(
            r.record_type == record_type.upper()
            and r.record_name == record_name.lower()
            and expected_value in r.record_value
            for r in self._zones.get(zone_id, [])
        )


mock_dns_adapter = MockDNSProviderAdapter()
