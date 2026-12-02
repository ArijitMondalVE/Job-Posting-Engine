from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Schema for application health response."""

    status: str
    service: str
    version: str
    environment: str


class DependencyHealthStatus(BaseModel):
    """Schema for external dependency health response."""

    status: str
    dependency: str
    detail: str | None = None
