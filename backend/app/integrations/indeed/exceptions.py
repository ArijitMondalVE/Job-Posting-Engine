from typing import Any


class IndeedAPIError(Exception):
    """Structured error raised by Indeed OAuth or GraphQL clients."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "indeed_api_error",
        status_code: int = 502,
        retryable: bool = False,
        graphql_errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        self.graphql_errors = graphql_errors or []
        super().__init__(message)
