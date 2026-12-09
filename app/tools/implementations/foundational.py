"""Foundational tool implementations for Auto Engine."""

from __future__ import annotations

from typing import Any, Dict

from app.core.workflow_runner import WorkflowRunner


def _project_context(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    context = kwargs.get("execution_context", {})
    if not isinstance(context, dict):
        context = {}
    return {"project_id": context.get("project_id"), "request": context.get("request")}


def execute_database(**kwargs: Any) -> Dict[str, Any]:
    context = _project_context(kwargs)
    return {
        "operation": kwargs.get("operation", "prepare"),
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "project_id": context["project_id"],
        "message": "Database operation simulated; no production provider was contacted.",
    }


def execute_crm(**kwargs: Any) -> Dict[str, Any]:
    context = _project_context(kwargs)
    return {
        "operation": kwargs.get("operation", "prepare"),
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "project_id": context["project_id"],
        "message": "CRM operation simulated; no production provider was contacted.",
    }


def execute_workflow_engine(*, _executor: Any = None, **kwargs: Any) -> Dict[str, Any]:
    workflow = kwargs.get("workflow")
    if workflow is None:
        return {
            "operation": "workflow_execution",
            "status": "failed",
            "error": "No workflow definition was supplied.",
            "provider_contacted": False,
        }
    context = _project_context(kwargs)
    approvals = kwargs.get("approvals")
    dry_run = kwargs.get("dry_run", True)
    if _executor is None:
        from app.tools.executor import tool_executor as active_executor
    else:
        active_executor = _executor
    result = WorkflowRunner(active_executor).run(
        workflow,
        project_id=str(context.get("project_id") or ""),
        approvals=approvals,
        dry_run=bool(dry_run),
        stop_on_failure=bool(kwargs.get("stop_on_failure", True)),
    )
    payload = result.to_dict()
    payload.update({
        "success": result.success,
        "operation": "workflow_execution",
        "execution_mode": "controlled_local",
        "provider_contacted": False,
    })
    return payload


def register_foundational_implementations(executor: Any) -> None:
    executor.register_implementation("database", execute_database)
    executor.register_implementation("crm", execute_crm)
    executor.register_implementation(
        "workflow_engine",
        lambda **kwargs: execute_workflow_engine(_executor=executor, **kwargs),
    )
