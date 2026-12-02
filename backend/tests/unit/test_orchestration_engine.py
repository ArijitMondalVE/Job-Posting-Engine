import pytest

from app.orchestration.engine.dependency_resolver import (
    WorkflowDependencyError,
    evaluate_restricted_condition,
    validate_step_dag,
)
from app.orchestration.engine.retry_manager import (
    classify_step_error,
    compute_next_retry_at,
)
from app.orchestration.engine.state_machine import (
    InvalidOrchestrationTransitionError,
    transition_execution_status,
    transition_step_status,
)
from app.orchestration.executors.handler_registry import validate_handler_type
from app.orchestration.scheduling.scheduler_service import (
    ScheduleError,
    validate_schedule_config,
)


def test_dag_validation_and_restricted_conditions() -> None:
    validate_step_dag(
        [
            {"step_key": "s1", "dependencies": []},
            {"step_key": "s2", "dependencies": ["s1"]},
        ]
    )
    with pytest.raises(WorkflowDependencyError):
        validate_step_dag(
            [
                {"step_key": "s1", "dependencies": ["s2"]},
                {"step_key": "s2", "dependencies": ["s1"]},
            ]
        )
    with pytest.raises(WorkflowDependencyError):
        validate_step_dag([{"step_key": "s1", "dependencies": ["missing"]}])

    assert evaluate_restricted_condition(
        {"field": "env", "op": "equals", "value": "mock"}, {"env": "mock"}
    )
    assert not evaluate_restricted_condition(
        {"field": "env", "op": "equals", "value": "mock"}, {"env": "prod"}
    )


def test_state_machine_and_retry_classification() -> None:
    assert transition_execution_status("PENDING", "RUNNING") == "RUNNING"
    assert transition_execution_status("RUNNING", "WAITING_FOR_APPROVAL") == "WAITING_FOR_APPROVAL"
    with pytest.raises(InvalidOrchestrationTransitionError):
        transition_execution_status("COMPLETED", "RUNNING")
    with pytest.raises(InvalidOrchestrationTransitionError):
        transition_step_status("SUCCEEDED", "RUNNING")

    assert classify_step_error("rate_limited") == "RETRYABLE"
    assert classify_step_error("authorization_revoked") == "PERMANENT"
    assert classify_step_error("unknown_outcome") == "AMBIGUOUS"
    assert compute_next_retry_at(2, {"strategy": "EXPONENTIAL_BACKOFF", "initial_delay_seconds": 10}) is not None


def test_handler_registry_and_schedule_validation() -> None:
    validate_handler_type("JOB_GENERATION")
    with pytest.raises(ValueError):
        validate_handler_type("ARBITRARY_PYTHON_EVAL")

    validate_schedule_config("RECURRING", "0 * * * *", None)
    with pytest.raises(ScheduleError):
        validate_schedule_config("RECURRING", "invalid cron", None)
