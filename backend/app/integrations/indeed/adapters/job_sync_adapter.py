from abc import ABC, abstractmethod
from typing import Any

from app.integrations.indeed.client import IndeedGraphQLClient
from app.integrations.indeed.exceptions import IndeedAPIError
from app.integrations.indeed.graphql.documents import (
    CREATE_SOURCED_JOB_POSTINGS,
    EXPIRE_SOURCED_JOBS,
    FIND_EMPLOYER_JOBS_PARTNER,
)
from app.integrations.indeed.schemas import IndeedJobSyncResult, SourcedJobPostingContract


class BaseIndeedJobSyncAdapter(ABC):
    """Contract for Indeed Job Sync API operations."""

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check connectivity to Indeed OAuth/GraphQL."""

    @abstractmethod
    async def find_employer_jobs(self, *, first: int = 10) -> IndeedJobSyncResult:
        """Read-only lookup of partner jobs."""

    @abstractmethod
    async def create_sourced_job_postings(
        self, postings: list[SourcedJobPostingContract]
    ) -> IndeedJobSyncResult:
        """Contract for Phase 8 job creation (gated in Phase 6)."""

    @abstractmethod
    async def expire_sourced_jobs(self, sourced_posting_ids: list[str]) -> IndeedJobSyncResult:
        """Contract for Phase 8 job expiration (gated in Phase 6)."""


class IndeedJobSyncAdapter(BaseIndeedJobSyncAdapter):
    """Live/sandbox adapter with strict Phase 6 production-mutation gate."""

    def __init__(
        self,
        *,
        graphql_client: IndeedGraphQLClient,
        environment: str = "sandbox",
        production_publishing_enabled: bool = False,
    ) -> None:
        self._gql = graphql_client
        self._environment = environment
        self._production_publishing_enabled = production_publishing_enabled

    def _enforce_mutation_gate(self) -> None:
        if not self._production_publishing_enabled or self._environment == "production":
            raise IndeedAPIError(
                "Production job publishing is disabled in Phase 6",
                code="production_publishing_disabled",
                status_code=403,
                retryable=False,
            )

    async def health_check(self) -> dict[str, Any]:
        res = await self._gql.execute(
            query=FIND_EMPLOYER_JOBS_PARTNER, variables={"first": 1}, is_mutation=False
        )
        return {"healthy": True, "environment": self._environment, "data": res.data}

    async def find_employer_jobs(self, *, first: int = 10) -> IndeedJobSyncResult:
        res = await self._gql.execute(
            query=FIND_EMPLOYER_JOBS_PARTNER, variables={"first": first}, is_mutation=False
        )
        return IndeedJobSyncResult(
            operation="findEmployerJobsPartner",
            status="ok",
            details=res.data or {},
        )

    async def create_sourced_job_postings(
        self, postings: list[SourcedJobPostingContract]
    ) -> IndeedJobSyncResult:
        self._enforce_mutation_gate()
        res = await self._gql.execute(
            query=CREATE_SOURCED_JOB_POSTINGS,
            variables={"input": {"jobPostings": [p.model_dump() for p in postings]}},
            is_mutation=True,
        )
        return IndeedJobSyncResult(
            operation="createSourcedJobPostings",
            status="ok",
            details=res.data or {},
        )

    async def expire_sourced_jobs(self, sourced_posting_ids: list[str]) -> IndeedJobSyncResult:
        self._enforce_mutation_gate()
        res = await self._gql.execute(
            query=EXPIRE_SOURCED_JOBS,
            variables={"input": {"sourcedPostingIds": sourced_posting_ids}},
            is_mutation=True,
        )
        return IndeedJobSyncResult(
            operation="expireSourcedJobsBySourcedPostingId",
            status="ok",
            details=res.data or {},
        )


class MockIndeedJobSyncAdapter(BaseIndeedJobSyncAdapter):
    """Mock adapter for automated tests and offline development."""

    async def health_check(self) -> dict[str, Any]:
        return {"healthy": True, "environment": "mock", "mock": True}

    async def find_employer_jobs(self, *, first: int = 10) -> IndeedJobSyncResult:
        return IndeedJobSyncResult(
            operation="findEmployerJobsPartner",
            status="ok",
            details={"edges": [], "mock": True},
        )

    async def create_sourced_job_postings(
        self, postings: list[SourcedJobPostingContract]
    ) -> IndeedJobSyncResult:
        raise IndeedAPIError(
            "Production job publishing is disabled in Phase 6",
            code="production_publishing_disabled",
            status_code=403,
            retryable=False,
        )

    async def expire_sourced_jobs(self, sourced_posting_ids: list[str]) -> IndeedJobSyncResult:
        raise IndeedAPIError(
            "Production job publishing is disabled in Phase 6",
            code="production_publishing_disabled",
            status_code=403,
            retryable=False,
        )
