from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class OAuthTokenData(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_at: datetime


class GraphQLResponse(BaseModel):
    data: dict[str, Any] | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


class SourcedJobPostingContract(BaseModel):
    """Typed contract for future Phase 8 createSourcedJobPostings submissions."""

    sourced_posting_id: str
    employer_id: str
    title: str
    career_site_url: str
    description: str


class IndeedJobSyncResult(BaseModel):
    """Normalized result of a Job Sync query or sandbox/mock operation."""

    operation: str
    status: str
    details: dict[str, Any] = Field(default_factory=dict)
