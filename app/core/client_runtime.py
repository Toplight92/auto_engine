"""Independent client runtime contract generation.

The contract describes the runtime boundary required for a delivered client
product. It is planning metadata only; it does not provision infrastructure.
"""
from __future__ import annotations

import re
from typing import Any, Iterable


def _safe_namespace(project_id: str) -> str:
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("A non-empty project_id is required.")
    value = re.sub(r"[^a-zA-Z0-9-]+", "-", project_id.strip()).strip("-").lower()
    if not value:
        raise ValueError("project_id does not contain a usable namespace.")
    return value[:63].strip("-")


def build_client_runtime_manifest(
    *,
    project_id: str,
    client_name: str | None,
    project_code: str | None = None,
    required_capabilities: Iterable[str] = (),
    integrations: Iterable[Any] = (),
    workflow_trigger: str = "",
) -> dict[str, Any]:
    """Describe an isolated, client-owned runtime without claiming deployment."""
    namespace = _safe_namespace(project_id)
    if project_code is not None and (
        not isinstance(project_code, str)
        or not re.fullmatch(r"AE-[0-9]{4}-[0-9]{6}", project_code)
    ):
        raise ValueError("A valid permanent project_code is required.")
    capabilities = sorted({
        str(item).strip() for item in required_capabilities
        if isinstance(item, str) and item.strip()
    })
    integration_names = []
    for item in integrations:
        name = item.get("system") if isinstance(item, dict) else getattr(item, "system", None)
        if isinstance(name, str) and name.strip():
            integration_names.append(name.strip())

    trigger = workflow_trigger.strip().lower() if isinstance(workflow_trigger, str) else ""
    scheduled = any(token in trigger for token in ("schedule", "recurring", "cron", "delayed", "timer"))

    services = [
        {"name": "client_application", "required": True, "purpose": "Serve the client's application and API."},
        {"name": "client_database", "required": True, "purpose": "Store this client's data in an isolated database or schema."},
        {"name": "client_background_worker", "required": bool(capabilities), "purpose": "Run this client's asynchronous jobs independently."},
    ]
    if scheduled:
        services.append({
            "name": "client_scheduler",
            "required": True,
            "purpose": "Run this client's scheduled jobs inside the client deployment.",
        })

    return {
        "schema_version": "1.0",
        "project_id": project_id,
        "project_code": project_code,
        "client_name": client_name or "Client",
        "tenant_namespace": namespace,
        "ownership": {
            "product_owner": "client",
            "runtime_operator": "client_or_authorized_hosting_provider",
            "auto_engine_dependency_after_handover": False,
        },
        "deployment": {
            "status": "not_deployed",
            "mode": "independent_client_runtime",
            "provisioning_implemented": False,
            "note": "This is a deployment contract, not proof that infrastructure or application code has been provisioned.",
        },
        "isolation": {
            "application_instance_per_client": True,
            "data_boundary": "separate_database_or_strictly_isolated_schema",
            "credentials_boundary": "separate_client_scoped_secrets",
            "namespace": namespace,
        },
        "runtime_services": services,
        "integrations": sorted(set(integration_names)),
        "required_capabilities": capabilities,
        "operations": {
            "background_jobs_run_without_auto_engine": True,
            "client_managed_backups_required": True,
            "health_checks_required": True,
            "logs_and_alerting_required": True,
            "documented_restore_procedure_required": True,
        },
        "secrets": {
            "store_secret_values_in_manifest": False,
            "provision_per_client_environment": True,
            "rotate_and_revoke_independently": True,
        },
        "handover": {
            "client_receives_source_or_build_artifacts": True,
            "client_receives_deployment_and_operations_documentation": True,
            "ongoing_auto_engine_maintenance_is_optional": True,
        },
    }
