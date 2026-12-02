class DomainProviderError(Exception):
    """Structured error raised by registrar, DNS, or email provider adapters."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        status_code: int = 502,
        retryable: bool = False,
    ) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(message)
