"""Foundational tool implementations for Auto Engine.

These implementations provide safe local execution primitives for the
foundational database, CRM, and workflow-engine capabilities.

They do not connect to external production providers. Provider-specific
adapters can replace these implementations later.
"""

from __future__ import annotations

from typing import Any, Dict



def _project_context(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Extract safe execution context from tool arguments."""
    context = kwargs.get("execution_context", {})
    if not isinstance(context, dict):
        context = {}

    return {
        "project_id": context.get("project_id"),
        "request": context.get("request"),
    }


def execute_database(**kwargs: Any) -> Dict[str, Any]:
    """Execute a safe local database operation."""
    context = _project_context(kwargs)

    return {
        "operation": kwargs.get("operation", "prepare"),
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "project_id": context["project_id"],
        "message": "Database operation simulated by the local reference implementation; no production provider was contacted.",
    }


def execute_crm(**kwargs: Any) -> Dict[str, Any]:
    """Execute a safe local CRM operation."""
    context = _project_context(kwargs)

    return {
        "operation": kwargs.get("operation", "prepare"),
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "project_id": context["project_id"],
        "message": "CRM operation simulated by the local reference implementation; no production provider was contacted.",
    }


def execute_workflow_engine(**kwargs: Any) -> Dict[str, Any]:
    """Execute the workflow definition supplied by the orchestration layer."""
    context = _project_context(kwargs)

    workflow = kwargs.get("workflow")

    if workflow is None:
        return {
            "operation": "workflow_execution",
            "status": "failed",
            "project_id": context["project_id"],
            "error": "No workflow definition was supplied.",
        }

    steps = getattr(workflow, "steps", [])

    return {
        "operation": "workflow_execution",
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "project_id": context["project_id"],
        "workflow_name": getattr(workflow, "name", None),
        "step_count": len(steps),
        "message": "Workflow execution simulated by the local reference implementation; no production provider was contacted.",
    }


def register_foundational_implementations(executor: ToolExecutor) -> None:
    """Register foundational callable implementations."""
    executor.register_implementation("database", execute_database)
    executor.register_implementation("crm", execute_crm)
    executor.register_implementation(
        "workflow_engine",
        execute_workflow_engine,
    )
