from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Automated Company & Indeed Job Posting Engine"
    APP_VERSION: str = "0.2.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    FRONTEND_URL: str = "http://localhost:5173"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    BACKEND_URL: str = "http://localhost:8000"
    EXPOSE_API_DOCS: bool = True

    SECRET_KEY: str = "change-me-in-production"
    JWT_SECRET_KEY: str = "change-me-in-production-jwt-secret-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "automated-job-engine-api"
    JWT_AUDIENCE: str = "automated-job-engine-client"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 30
    ALLOW_PUBLIC_REGISTRATION: bool = True

    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None

    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/automated_job_engine"
    )
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # External integration keys (optional for Phase 3 startup)
    COMPANIES_HOUSE_API_KEY: str = ""
    COMPANIES_HOUSE_BASE_URL: str = "https://api.company-information.service.gov.uk"
    REGISTRY_HTTP_TIMEOUT_SECONDS: float = 10.0
    OPENAI_API_KEY: str = ""
    AI_PROVIDER: str = "mock"
    AI_MODEL: str = "gpt-4o-mini"
    AI_API_KEY: str = ""
    AI_BASE_URL: str = "https://api.openai.com/v1"
    AI_TIMEOUT_SECONDS: float = 60.0
    AI_MAX_RETRIES: int = 2
    AI_MAX_INPUT_TOKENS: int = 12000
    AI_MAX_OUTPUT_TOKENS: int = 4000
    ANTHROPIC_API_KEY: str = ""
    INDEED_CLIENT_ID: str = ""
    INDEED_CLIENT_SECRET: str = ""
    INDEED_ENVIRONMENT: str = "sandbox"
    INDEED_OAUTH_TOKEN_URL: str = "https://apis.indeed.com/oauth/v2/tokens"
    INDEED_GRAPHQL_URL: str = "https://apis.indeed.com/graphql"
    INDEED_PRODUCTION_PUBLISHING_ENABLED: bool = False
    PUBLISHING_PROVIDER: str = "mock"
    PUBLISHING_MIN_QUALITY_SCORE: int = 60
    APPROVAL_REQUIRE_SEPARATION_OF_DUTIES: bool = True
    JOB_MODIFICATION_ENABLED: bool = True
    REMOTE_ELIGIBILITY_REVIEW_REQUIRED: bool = True
    JOB_MODIFICATION_MAX_RETRIES: int = 2
    JOB_MODIFICATION_TIMEOUT_SECONDS: float = 60.0
    AUTOMATION_ENABLED: bool = True
    AUTOMATION_MAX_CONCURRENT_WORKFLOWS: int = 25
    AUTOMATION_MAX_CONCURRENT_STEPS_PER_COMPANY: int = 5
    AUTOMATION_DEFAULT_STEP_TIMEOUT_SECONDS: int = 120
    AUTOMATION_DEFAULT_MAX_RETRIES: int = 3
    AUTOMATION_RECOVERY_INTERVAL_SECONDS: int = 60
    AUTOMATION_EVENT_BATCH_SIZE: int = 50
    AUTOMATION_WORKER_LEASE_SECONDS: int = 180
    AUTOMATION_SCHEDULER_ENABLED: bool = True
    ANALYTICS_ENABLED: bool = True
    ANALYTICS_REFRESH_INTERVAL_SECONDS: int = 300
    ANALYTICS_SNAPSHOT_RETENTION_DAYS: int = 90
    MONITORING_ENABLED: bool = True
    MONITORING_HEALTH_CHECK_INTERVAL_SECONDS: int = 60
    MONITORING_ALERT_EVALUATION_INTERVAL_SECONDS: int = 60
    MONITORING_QUEUE_BACKLOG_WARNING_THRESHOLD: int = 100
    MONITORING_QUEUE_BACKLOG_CRITICAL_THRESHOLD: int = 500
    REPORT_MAX_EXPORT_ROWS: int = 10000
    REPORT_RETENTION_DAYS: int = 30
    CLOUDFLARE_API_TOKEN: str = ""
    DOMAIN_PROVIDER: str = "mock"
    DNS_PROVIDER: str = "mock"
    EMAIL_PROVIDER: str = "mock"
    DOMAIN_VERIFICATION_TTL_SECONDS: int = 86400
    DNS_PROPAGATION_CHECK_INTERVAL_SECONDS: int = 30

    # Phase 12: Security, Rate Limiting & Production Feature Flags
    AUTH_RATE_LIMIT_ENABLED: bool = True
    AUTH_RATE_LIMIT_REQUESTS: int = 60
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    MAX_REQUEST_BODY_BYTES: int = 15_728_640
    SCHEDULED_REPORT_DELIVERY_ENABLED: bool = False
    TURNSTILE_ENABLED: bool = False
    TURNSTILE_SECRET_KEY: str = ""

    @property
    def allowed_origins_list(self) -> list[str]:
        """Return deduplicated list of approved CORS origins."""
        origins = [
            o.strip().rstrip("/") for o in self.ALLOWED_ORIGINS.split(",") if o.strip()
        ]
        if self.FRONTEND_URL:
            frontend = self.FRONTEND_URL.strip().rstrip("/")
            if frontend and frontend not in origins:
                origins.append(frontend)
        if self.ENVIRONMENT.lower() != "production":
            for origin in list(origins):
                if "localhost" in origin:
                    alt = origin.replace("localhost", "127.0.0.1")
                    if alt not in origins:
                        origins.append(alt)
                elif "127.0.0.1" in origin:
                    alt = origin.replace("127.0.0.1", "localhost")
                    if alt not in origins:
                        origins.append(alt)
        return origins

    def validate_production_safety(self) -> None:
        """Fail closed if production environment has insecure defaults or missing secrets."""
        if self.ENVIRONMENT.lower() != "production":
            return
        errors: list[str] = []
        if self.DEBUG:
            errors.append("DEBUG must be false in production")
        if not self.SECRET_KEY or self.SECRET_KEY.startswith("change-me"):
            errors.append("SECRET_KEY must be set to a strong non-default secret in production")
        if (
            not self.JWT_SECRET_KEY
            or self.JWT_SECRET_KEY.startswith("change-me")
            or len(self.JWT_SECRET_KEY) < 32
        ):
            errors.append(
                "JWT_SECRET_KEY must be a non-default secret of at least 32 characters in production"
            )
        if not self.COOKIE_SECURE:
            errors.append("COOKIE_SECURE must be true in production")
        if self.INDEED_PRODUCTION_PUBLISHING_ENABLED and self.PUBLISHING_PROVIDER == "mock":
            errors.append(
                "PUBLISHING_PROVIDER cannot be 'mock' when INDEED_PRODUCTION_PUBLISHING_ENABLED=true"
            )
        if errors:
            raise ValueError("Unsafe production configuration: " + "; ".join(errors))


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
