"""Constants and state-transition validator for JobModificationProposal."""

from __future__ import annotations

MODIFICATION_TYPES = {
    "DESCRIPTION_OPTIMIZATION",
    "TITLE_OPTIMIZATION",
    "RESPONSIBILITY_REFINEMENT",
    "REQUIREMENT_REFINEMENT",
    "SKILLS_OPTIMIZATION",
    "ONSITE_TO_HYBRID",
    "ONSITE_TO_REMOTE",
    "HYBRID_TO_REMOTE",
    "REMOTE_TO_HYBRID",
    "HYBRID_TO_ONSITE",
    "REMOTE_TO_ONSITE",
    "CUSTOM_MODIFICATION",
}

WORK_ARRANGEMENTS = {"ONSITE", "HYBRID", "REMOTE", "UNKNOWN"}

VALID_PROPOSAL_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"PROCESSING", "GENERATED", "CANCELLED", "FAILED"},
    "PROCESSING": {
        "GENERATED",
        "NEEDS_CLARIFICATION",
        "NEEDS_REVIEW",
        "FAILED",
        "CANCELLED",
    },
    "GENERATED": {
        "GENERATED",
        "NEEDS_CLARIFICATION",
        "NEEDS_REVIEW",
        "ACCEPTED_FOR_EDITING",
        "REJECTED",
        "SUPERSEDED",
        "CANCELLED",
    },
    "NEEDS_CLARIFICATION": {
        "GENERATED",
        "NEEDS_REVIEW",
        "ACCEPTED_FOR_EDITING",
        "REJECTED",
        "SUPERSEDED",
        "CANCELLED",
    },
    "NEEDS_REVIEW": {
        "GENERATED",
        "ACCEPTED_FOR_EDITING",
        "REJECTED",
        "SUPERSEDED",
        "CANCELLED",
    },
    "ACCEPTED_FOR_EDITING": set(),
    "REJECTED": {"GENERATED", "SUPERSEDED"},
    "SUPERSEDED": set(),
    "FAILED": {"PROCESSING", "GENERATED", "CANCELLED"},
    "CANCELLED": set(),
}


class InvalidProposalTransitionError(ValueError):
    """Raised when an invalid modification proposal state transition is attempted."""


def transition_proposal_status(current_status: str, target_status: str) -> str:
    """Validate and return target_status or raise InvalidProposalTransitionError."""
    allowed = VALID_PROPOSAL_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise InvalidProposalTransitionError(
            f"Invalid proposal transition from '{current_status}' to '{target_status}'."
        )
    return target_status
