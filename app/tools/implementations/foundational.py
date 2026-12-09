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
    """Delegate database operations to the scoped PostgreSQL adapter."""
    from app.tools.implementations.postgres_database import execute_postgres_database
    # Connection factories are an internal test seam, never a client-supplied tool argument.
    kwargs.pop("connection_factory", None)
    return execute_postgres_database(**kwargs)


def execute_crm(**kwargs: Any) -> Dict[str, Any]:
    """Delegate CRM operations to the HubSpot provider adapter."""
    from app.tools.implementations.hubspot_crm import execute_hubspot_crm
    return execute_hubspot_crm(**kwargs)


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
    from app.tools.implementations.postgres_database import (
        database_configured,
        execute_postgres_database,
    )

    database_tool = executor.registry.get("database")
    if database_tool is not None:
        database_tool.metadata.update({
            "execution_status": "provider_configured" if database_configured() else "provider_unconfigured",
            "backend": "postgresql",
            "production_ready": "false",
            "integration_gap": "Configure the database URL and table allowlist, then run an approved test_connection.",
        })

    def database_implementation(**kwargs: Any) -> Dict[str, Any]:
        # Never permit a workflow/client argument to inject executable Python.
        kwargs.pop("connection_factory", None)
        result = execute_postgres_database(**kwargs)
        if database_tool is not None:
            if result.get("status") == "verified":
                database_tool.metadata.update({
                    "execution_status": "provider_verified",
                    "backend": "postgresql",
                    "production_ready": "true",
                    "integration_gap": "",
                })
            elif result.get("status") in {
                "provider_unconfigured", "connection_or_query_failed",
            }:
                database_tool.metadata.update({
                    "execution_status": "provider_unconfigured" if result.get("status") == "provider_unconfigured" else "provider_configured",
                    "backend": "postgresql",
                    "production_ready": "false",
                    "integration_gap": "PostgreSQL connection must be successfully verified before production use.",
                })
        return result

    executor.register_implementation("database", database_implementation)

    from app.tools.implementations.hubspot_crm import (
        execute_hubspot_crm,
        hubspot_configured,
    )

    crm_tool = executor.registry.get("crm")
    if crm_tool is not None:
        crm_tool.metadata.update({
            "execution_status": "provider_configured" if hubspot_configured() else "provider_unconfigured",
            "backend": "hubspot",
            "production_ready": "false",
            "integration_gap": "Run an approved HubSpot test_connection operation before production use.",
        })

    def crm_implementation(**kwargs: Any) -> Dict[str, Any]:
        result = execute_hubspot_crm(**kwargs)
        if crm_tool is not None:
            if result.get("status") == "verified":
                crm_tool.metadata.update({
                    "execution_status": "provider_verified",
                    "backend": "hubspot",
                    "production_ready": "true",
                    "integration_gap": "",
                })
            elif result.get("status") in {
                "provider_unconfigured", "provider_rejected",
                "connection_failed", "invalid_provider_response",
            }:
                crm_tool.metadata.update({
                    "execution_status": "provider_unconfigured" if result.get("status") == "provider_unconfigured" else "provider_configured",
                    "backend": "hubspot",
                    "production_ready": "false",
                    "integration_gap": "HubSpot connection must be successfully verified before production use.",
                })
        return result

    executor.register_implementation("crm", crm_implementation)
    executor.register_implementation(
        "workflow_engine",
        lambda **kwargs: execute_workflow_engine(_executor=executor, **kwargs),
    )
