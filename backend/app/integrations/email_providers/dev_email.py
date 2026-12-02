import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class EmailMessage:
    """Represents an outbound email message."""

    to_email: str
    subject: str
    body: str


class DevEmailAdapter:
    """Development/test email adapter that captures messages without external SMTP."""

    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    async def send_password_reset_email(self, *, to_email: str, reset_url: str) -> None:
        """Capture a password reset email without logging the raw reset token."""
        self.outbox.append(
            EmailMessage(
                to_email=to_email,
                subject="Password Reset Request",
                body=f"Reset your password using: {reset_url}",
            )
        )
        logger.info("Password reset email queued via DevEmailAdapter for %s", to_email)


dev_email_adapter = DevEmailAdapter()
