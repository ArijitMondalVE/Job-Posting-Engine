"""DAG dependency validation and ready-step resolution (no eval/arbitrary code)."""

from __future__ import annotations

from typing import Any


class WorkflowDependencyError(ValueError):
    """Raised when workflow step dependencies contain cycles or unknown step keys."""


def validate_step_dag(steps: list[dict[str, Any]]) -> None:
    """Validate that all step dependencies exist and form an acyclic DAG."""
    keys = {s["step_key"] for s in steps}
    if len(keys) != len(steps):
        raise WorkflowDependencyError("Duplicate step_key detected in workflow definition.")

    adj: dict[str, list[str]] = {s["step_key"]: list(s.get("dependencies") or []) for s in steps}
    for step_key, deps in adj.items():
        for dep in deps:
            if dep not in keys:
                raise WorkflowDependencyError(
                    f"Step '{step_key}' depends on unknown step '{dep}'."
                )

    visiting: set[str] = set()
    visited: set[str] = set()

    def _dfs(node: str) -> None:
        if node in visiting:
            raise WorkflowDependencyError(
                f"Cyclic dependency detected involving step '{node}'."
            )
        if node in visited:
            return
        visiting.add(node)
        for dep in adj[node]:
            _dfs(dep)
        visiting.remove(node)
        visited.add(node)

    for key in keys:
        _dfs(key)


def evaluate_restricted_condition(
    condition: dict[str, Any] | None, context: dict[str, Any]
) -> bool:
    """Evaluate a safe, restricted JSON condition without eval."""
    if not condition:
        return True
    field = condition.get("field")
    op = condition.get("op", "equals")
    expected = condition.get("value")
    actual = context.get(field) if field else None

    if op == "equals":
        return actual == expected
    if op == "not_equals":
        return actual != expected
    if op == "exists":
        return actual is not None
    if op == "in" and isinstance(expected, list):
        return actual in expected
    return False


def get_ready_step_keys(
    step_defs: list[Any],
    step_execs_by_key: dict[str, Any],
) -> list[str]:
    """Return step_keys whose dependencies have all SUCCEEDED (or SKIPPED)."""
    ready: list[str] = []
    for sdef in sorted(step_defs, key=lambda s: s.execution_order):
        sexec = step_execs_by_key.get(sdef.step_key)
        if sexec is None or sexec.status not in {"PENDING", "READY"}:
            continue
        deps = sdef.dependencies or []
        if all(
            step_execs_by_key.get(d) is not None
            and step_execs_by_key[d].status in {"SUCCEEDED", "SKIPPED"}
            for d in deps
        ):
            ready.append(sdef.step_key)
    return ready
