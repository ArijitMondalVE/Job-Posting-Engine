"""Central state-driven lifecycle transition validator for Jobs."""

from __future__ import annotations

VALID_JOB_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {
        "DRAFT",
        "GENERATION_PENDING",
        "GENERATED",
        "NEEDS_REVIEW",
        "PENDING_APPROVAL",
        "REJECTED",
        "ARCHIVED",
    },
    "GENERATION_PENDING": {"GENERATED", "NEEDS_REVIEW", "DRAFT", "ARCHIVED"},
    "GENERATED": {
        "GENERATED",
        "NEEDS_REVIEW",
        "VALIDATED",
        "PENDING_APPROVAL",
        "REJECTED",
        "ARCHIVED",
    },
    "NEEDS_REVIEW": {
        "NEEDS_REVIEW",
        "VALIDATED",
        "PENDING_APPROVAL",
        "DRAFT",
        "REJECTED",
        "ARCHIVED",
    },
    "VALIDATED": {
        "VALIDATED",
        "NEEDS_REVIEW",
        "PENDING_APPROVAL",
        "DRAFT",
        "ARCHIVED",
    },
    "PENDING_APPROVAL": {
        "APPROVED",
        "REJECTED",
        "CHANGES_REQUESTED",
        "NEEDS_REVIEW",
        "ARCHIVED",
    },
    "APPROVED": {
        "NEEDS_REVIEW",
        "PUBLISHING_ELIGIBILITY_CHECK",
        "PUBLISHING_BLOCKED",
        "READY_TO_PUBLISH",
        "PUBLISH_REQUESTED",
        "PUBLISHING",
        "PUBLISHED",
        "PUBLISH_FAILED",
        "PUBLISH_STATUS_UNKNOWN",
        "ARCHIVED",
    },
    "REJECTED": {"DRAFT", "NEEDS_REVIEW", "GENERATED", "PENDING_APPROVAL", "ARCHIVED"},
    "CHANGES_REQUESTED": {
        "DRAFT",
        "NEEDS_REVIEW",
        "GENERATED",
        "PENDING_APPROVAL",
        "ARCHIVED",
    },
    "PUBLISHING_ELIGIBILITY_CHECK": {
        "PUBLISHING_BLOCKED",
        "READY_TO_PUBLISH",
        "PUBLISH_REQUESTED",
        "APPROVED",
        "ARCHIVED",
    },
    "PUBLISHING_BLOCKED": {
        "PUBLISHING_ELIGIBILITY_CHECK",
        "READY_TO_PUBLISH",
        "APPROVED",
        "NEEDS_REVIEW",
        "ARCHIVED",
    },
    "READY_TO_PUBLISH": {
        "PUBLISH_REQUESTED",
        "PUBLISHING",
        "PUBLISHING_BLOCKED",
        "ARCHIVED",
    },
    "PUBLISH_REQUESTED": {
        "PUBLISHING",
        "PUBLISHED",
        "PUBLISH_FAILED",
        "PUBLISH_STATUS_UNKNOWN",
        "PUBLISHING_BLOCKED",
    },
    "PUBLISHING": {
        "PUBLISHED",
        "PUBLISH_FAILED",
        "PUBLISH_STATUS_UNKNOWN",
    },
    "PUBLISHED": {
        "UPDATE_PENDING",
        "EXPIRY_PENDING",
        "EXPIRED",
        "NEEDS_REVIEW",
        "ARCHIVED",
    },
    "PUBLISH_FAILED": {
        "PUBLISH_REQUESTED",
        "PUBLISHING",
        "APPROVED",
        "NEEDS_REVIEW",
        "ARCHIVED",
    },
    "PUBLISH_STATUS_UNKNOWN": {
        "PUBLISHED",
        "PUBLISH_FAILED",
        "PUBLISH_STATUS_UNKNOWN",
        "EXPIRY_PENDING",
        "EXPIRED",
    },
    "UPDATE_PENDING": {"PUBLISHED", "PUBLISH_FAILED", "PUBLISH_STATUS_UNKNOWN"},
    "EXPIRY_PENDING": {"EXPIRED", "PUBLISH_FAILED", "PUBLISH_STATUS_UNKNOWN"},
    "EXPIRED": {"NEEDS_REVIEW", "ARCHIVED", "PUBLISH_REQUESTED"},
    "ARCHIVED": set(),
}


class InvalidJobTransitionError(ValueError):
    """Raised when an invalid job status transition is attempted."""


def transition_job_status(current_status: str, target_status: str) -> str:
    """Validate and return target_status, or raise InvalidJobTransitionError."""
    allowed = VALID_JOB_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise InvalidJobTransitionError(
            f"Invalid job status transition from '{current_status}' to '{target_status}'."
        )
    return target_status
