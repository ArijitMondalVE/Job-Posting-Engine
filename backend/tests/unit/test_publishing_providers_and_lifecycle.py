import uuid

import pytest

from app.core.config import Settings
from app.integrations.publishing.exceptions import (
    PublishingAuthError,
    PublishingGateClosedError,
    PublishingRateLimitError,
    PublishingTransientError,
    PublishingUnknownOutcomeError,
    PublishingValidationError,
)
from app.integrations.publishing.factory import get_publishing_provider
from app.integrations.publishing.providers.indeed_provider import (
    IndeedPublishingProvider,
)
from app.integrations.publishing.providers.mock_provider import MockPublishingProvider
from app.integrations.publishing.schemas import PublishingPayload
from app.models.indeed import IndeedEmployerMapping
from app.models.job_generation import Job, JobGenerationVersion
from app.services.publishing.indeed_mapper import (
    MAPPING_VERSION,
    map_job_version_to_publishing_payload,
)
from app.services.publishing.lifecycle_service import (
    InvalidJobTransitionError,
    transition_job_status,
)


def _sample_payload() -> PublishingPayload:
    return PublishingPayload(
        job_id=str(uuid.uuid4()),
        job_version_id=str(uuid.uuid4()),
        company_id=str(uuid.uuid4()),
        indeed_employer_id="emp-123",
        sourced_posting_id="ajpe-job-123",
        title="Senior Backend Engineer",
        description="Build reliable services.",
        location="London, UK",
        employment_type="FULL_TIME",
        idempotency_key="idem-1",
    )


def test_lifecycle_transition_validation() -> None:
    assert transition_job_status("GENERATED", "PENDING_APPROVAL") == "PENDING_APPROVAL"
    assert transition_job_status("PENDING_APPROVAL", "APPROVED") == "APPROVED"
    assert transition_job_status("APPROVED", "PUBLISHED") == "PUBLISHED"
    with pytest.raises(InvalidJobTransitionError):
        transition_job_status("ARCHIVED", "PUBLISHED")
    with pytest.raises(InvalidJobTransitionError):
        transition_job_status("DRAFT", "PUBLISHED")


@pytest.mark.asyncio
async def test_mock_publishing_provider_scenarios() -> None:
    payload = _sample_payload()

    ok = await MockPublishingProvider(scenario="success").publish_job(payload)
    assert ok.status == "PUBLISHED"
    assert ok.is_mock is True
    assert ok.environment == "mock"

    with pytest.raises(PublishingValidationError):
        await MockPublishingProvider(scenario="validation_rejected").publish_job(payload)

    with pytest.raises(PublishingAuthError):
        await MockPublishingProvider(scenario="auth_failure").publish_job(payload)

    with pytest.raises(PublishingRateLimitError):
        await MockPublishingProvider(scenario="rate_limited").publish_job(payload)

    with pytest.raises(PublishingTransientError):
        await MockPublishingProvider(scenario="transient_failure").publish_job(payload)

    with pytest.raises(PublishingUnknownOutcomeError):
        await MockPublishingProvider(scenario="unknown_outcome").publish_job(payload)

    expired = await MockPublishingProvider().expire_job(
        sourced_posting_id=payload.sourced_posting_id,
        indeed_employer_id=payload.indeed_employer_id,
        idempotency_key="exp-1",
    )
    assert expired.status == "EXPIRED"
    assert expired.is_mock is True


@pytest.mark.asyncio
async def test_indeed_provider_enforces_production_gates_without_mock_fallback() -> None:
    payload = _sample_payload()
    disabled_settings = Settings(
        INDEED_PRODUCTION_PUBLISHING_ENABLED=False,
        INDEED_CLIENT_ID="",
        INDEED_CLIENT_SECRET="",
    )
    provider = IndeedPublishingProvider(
        settings=disabled_settings,
        partner_approved=False,
        job_sync_provisioned=False,
        required_scopes_present=False,
    )
    with pytest.raises(PublishingGateClosedError) as exc_info:
        await provider.publish_job(payload)
    assert exc_info.value.code == "production_publishing_disabled"

    # Factory never silently falls back from indeed to mock
    resolved = get_publishing_provider("indeed")
    assert isinstance(resolved, IndeedPublishingProvider)


def test_indeed_mapper_preserves_stable_ids_and_version() -> None:
    job_id = uuid.uuid4()
    company_id = uuid.uuid4()
    ver_id = uuid.uuid4()
    job = Job(
        id=job_id,
        company_id=company_id,
        title="Platform Engineer",
        normalized_title="platform engineer",
        structured_data={"title": "Platform Engineer", "summary": "Summary"},
        employment_type="FULL_TIME",
        work_arrangement="HYBRID",
        location="London, UK",
        status="APPROVED",
        current_version_number=2,
    )
    version = JobGenerationVersion(
        id=ver_id,
        job_id=job_id,
        version_number=2,
        structured_output={
            "title": "Platform Engineer",
            "summary": "Build scalable systems.",
            "responsibilities": ["Design APIs"],
            "required_qualifications": ["Python"],
            "skills": ["Python", "PostgreSQL"],
        },
        provenance_metadata={},
        provider_metadata={},
        validation_result={"is_valid": True},
        quality_score=85,
    )
    emp_map = IndeedEmployerMapping(
        company_id=company_id,
        internal_employer_reference="ref-1",
        indeed_employer_id="indeed-emp-999",
        employer_display_name="Acme Ltd",
        mapping_status="MAPPED",
    )

    mapped = map_job_version_to_publishing_payload(
        job=job,
        version=version,
        employer_mapping=emp_map,
        idempotency_key="idem-map-1",
    )
    assert mapped.mapping_version == MAPPING_VERSION
    assert mapped.sourced_posting_id == f"ajpe-job-{job_id}"
    assert mapped.indeed_employer_id == "indeed-emp-999"
    assert mapped.job_version_id == str(ver_id)
