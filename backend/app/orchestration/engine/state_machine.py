"""Centralized state-transition validators for workflow definitions, executions, and steps."""

from __future__ import annotations

WORKFLOW_TYPES = {
    "COMPANY_ONBOARDING",
    "DOMAIN_PROVISIONING",
    "JOB_GENERATION",
    "JOB_MODIFICATION",
    "CONTROLLED_PUBLISHING",
    "SCHEDULED_MAINTENANCE",
}

DEFINITION_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"ACTIVE", "ARCHIVED"},
    "ACTIVE": {"PAUSED", "ARCHIVED"},
    "PAUSED": {"ACTIVE", "ARCHIVED"},
    "ARCHIVED": set(),
}

EXECUTION_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"QUEUED", "RUNNING", "CANCELLED", "FAILED"},
    "QUEUED": {"RUNNING", "PAUSED", "CANCELLED", "FAILED"},
    "RUNNING": {
        "RUNNING",
        "WAITING_FOR_APPROVAL",
        "PAUSED",
        "RETRY_WAIT",
        "COMPLETED",
        "COMPLETED_WITH_WARNINGS",
        "FAILED",
        "CANCELLED",
        "TIMED_OUT",
        "NEEDS_RECONCILIATION",
    },
    "WAITING_FOR_APPROVAL": {"RUNNING", "PAUSED", "CANCELLED", "FAILED", "TIMED_OUT"},
    "PAUSED": {"RUNNING", "QUEUED", "CANCELLED"},
    "RETRY_WAIT": {"RUNNING", "QUEUED", "FAILED", "CANCELLED"},
    "NEEDS_RECONCILIATION": {"RUNNING", "COMPLETED", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "COMPLETED_WITH_WARNINGS": set(),
    "FAILED": {"QUEUED", "RUNNING"},
    "CANCELLED": set(),
    "TIMED_OUT": {"QUEUED", "RUNNING", "FAILED"},
}

STEP_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"READY", "RUNNING", "WAITING_FOR_APPROVAL", "SKIPPED", "CANCELLED"},
    "READY": {"RUNNING", "SKIPPED", "CANCELLED"},
    "RUNNING": {
        "WAITING_FOR_APPROVAL",
        "RETRY_WAIT",
        "SUCCEEDED",
        "FAILED",
        "TIMED_OUT",
        "UNKNOWN",
        "CANCELLED",
    },
    "WAITING_FOR_APPROVAL": {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT"},
    "RETRY_WAIT": {"READY", "RUNNING", "FAILED", "CANCELLED"},
    "UNKNOWN": {"SUCCEEDED", "FAILED", "READY"},
    "SUCCEEDED": set(),
    "SKIPPED": set(),
    "FAILED": {"READY", "RETRY_WAIT"},
    "CANCELLED": set(),
    "TIMED_OUT": {"READY", "FAILED"},
}


class InvalidOrchestrationTransitionError(ValueError):
    """Raised when an invalid workflow, execution, or step transition is attempted."""


def transition_definition_status(current: str, target: str) -> str:
    if target not in DEFINITION_TRANSITIONS.get(current, set()):
        raise InvalidOrchestrationTransitionError(
            f"Invalid workflow definition transition: {current} -> {target}"
        )
    return target


def transition_execution_status(current: str, target: str) -> str:
    if target not in EXECUTION_TRANSITIONS.get(current, set()):
        raise InvalidOrchestrationTransitionError(
            f"Invalid execution transition: {current} -> {target}"
        )
    return target


def transition_step_status(current: str, target: str) -> str:
    if target not in STEP_TRANSITIONS.get(current, set()):
        raise InvalidOrchestrationTransitionError(
            f"Invalid step transition: {current} -> {target}"
        )
    return target
