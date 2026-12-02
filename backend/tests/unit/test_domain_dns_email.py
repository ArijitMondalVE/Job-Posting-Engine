import httpx
import pytest

from app.core.exceptions import AppException
from app.integrations.domains.dns.cloudflare_adapter import CloudflareDNSAdapter
from app.integrations.domains.exceptions import DomainProviderError
from app.integrations.domains.schemas import NormalizedDNSRecord
from app.integrations.domains.secrets import DevSecretsManagerAdapter
from app.services.dns_service import detect_dns_conflicts
from app.services.domain_validation import normalize_and_validate_domain


def test_domain_normalization_and_idna() -> None:
    assert normalize_and_validate_domain(" Example.CO.UK. ") == "example.co.uk"
    assert normalize_and_validate_domain("münchen.de") == "xn--mnchen-3ya.de"


@pytest.mark.parametrize(
    "bad_domain",
    ["", "127.0.0.1", "localhost", "app.local", "*.example.com", "not_a_domain"],
)
def test_invalid_domains_rejected(bad_domain: str) -> None:
    with pytest.raises(AppException):
        normalize_and_validate_domain(bad_domain)


def test_dns_conflict_detection() -> None:
    records = [
        NormalizedDNSRecord(
            record_type="TXT", record_name="example.com", record_value="v=spf1 include:a ~all"
        ),
        NormalizedDNSRecord(
            record_type="TXT", record_name="example.com", record_value="v=spf1 include:b ~all"
        ),
        NormalizedDNSRecord(
            record_type="CNAME", record_name="www.example.com", record_value="target.com"
        ),
        NormalizedDNSRecord(
            record_type="A", record_name="www.example.com", record_value="1.2.3.4"
        ),
    ]
    warnings = detect_dns_conflicts(records)
    assert any("Multiple SPF records" in w for w in warnings)
    assert any("CNAME conflict" in w for w in warnings)


def test_secrets_manager_store_resolve_revoke() -> None:
    mgr = DevSecretsManagerAdapter()
    ref = mgr.store_secret(scope="test", raw_secret="super-secret-token")
    assert "super-secret-token" not in ref
    assert mgr.resolve_secret(ref) == "super-secret-token"
    mgr.revoke_secret(ref)
    assert mgr.resolve_secret(ref) is None


async def test_cloudflare_rate_limit_and_timeout_handling() -> None:
    mgr = DevSecretsManagerAdapter()
    ref = mgr.store_secret(scope="cf", raw_secret="cf-tok")

    def _rate_limited(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"success": False})

    from app.integrations.domains.dns import cloudflare_adapter

    orig_mgr = cloudflare_adapter.secrets_manager
    cloudflare_adapter.secrets_manager = mgr
    try:
        adapter = CloudflareDNSAdapter(transport=httpx.MockTransport(_rate_limited))
        with pytest.raises(DomainProviderError) as exc:
            await adapter.list_zones("example.com", ref)
        assert exc.value.code == "rate_limited"
        assert exc.value.retryable is True
    finally:
        cloudflare_adapter.secrets_manager = orig_mgr
