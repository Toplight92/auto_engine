"""Compile approved project workflow steps into safe client task contracts.

This module creates declarative metadata only. It never executes a task, copies
client payloads, or turns arbitrary tool names into executable client code.
"""
from __future__ import annotations

import re
from typing import Any

PROJECT_CODE_PATTERN = re.compile(r"AE-[0-9]{4}-[0-9]{6}")

# The client runtime implements exactly these operations. Keep this registry in
# sync with app/core/client_runtime_package.py's generated tasks.py handlers.
RUNTIME_TASK_SCHEMAS: dict[str, dict[str, Any]] = {
    "validate_required_fields": {
        "type": "object",
        "required": ["data", "required_fields"],
        "properties": {
            "data": {"type": "object"},
            "required_fields": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": False,
    },
    "count_records": {
        "type": "object",
        "required": ["records"],
        "properties": {"records": {"type": "array"}},
        "additionalProperties": False,
    },
    "filter_records": {
        "type": "object",
        "required": ["records", "field", "equals"],
        "properties": {
            "records": {"type": "array", "items": {"type": "object"}},
            "field": {"type": "string", "minLength": 1},
            "equals": {},
        },
        "additionalProperties": False,
    },
    "map_fields": {
        "type": "object",
        "required": ["record", "mapping"],
        "properties": {
            "record": {"type": "object"},
            "mapping": {"type": "object", "additionalProperties": {"type": "string"}},
        },
        "additionalProperties": False,
    },
    "render_template": {
        "type": "object",
        "required": ["template", "values"],
        "properties": {
            "template": {"type": "string"},
            "values": {"type": "object"},
        },
        "additionalProperties": False,
    },
    "hubspot_crm": {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "minLength": 1},
            "properties": {"type": "object"},
            "contact_id": {"type": "string", "minLength": 1},
            "limit": {"type": "integer"},
            "after": {"type": "string"},
        },
        "additionalProperties": False,
    },
    "twilio_messaging": {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "minLength": 1},
            "channel": {"type": "string", "minLength": 1},
            "recipient": {"type": "string", "minLength": 1},
            "message": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
    "postgres_database": {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "minLength": 1},
            "table": {"type": "string", "minLength": 1},
            "columns": {"type": "array", "items": {"type": "string"}},
            "filters": {"type": "object"},
            "limit": {"type": "integer"},
            "values": {"type": "object"},
            "record_id": {},
            "id_column": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    },
    "email_message": {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "minLength": 1},
            "recipient": {"type": "string", "minLength": 1},
            "subject": {"type": "string"},
            "body": {"type": "string"},
        },
        "additionalProperties": False,
    },
}


def _read(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def compile_client_task_contract(
    *,
    project_id: str,
    project_code: str,
    workflow: Any,
    approved: bool,
) -> dict[str, Any]:
    """Compile explicitly mapped steps from an approved workflow.

    Workflow steps without an explicit runtime_task remain visible as unmapped;
    natural-language actions and arbitrary registered tools are never guessed
    or silently translated into client runtime operations.
    """
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("A non-empty internal project_id is required.")
    if not isinstance(project_code, str) or not PROJECT_CODE_PATTERN.fullmatch(project_code):
        raise ValueError("A valid permanent project_code is required.")
    if approved is not True:
        raise PermissionError("Client task contracts require explicit workflow approval.")

    raw_steps = _read(workflow, "steps", None)
    if not isinstance(raw_steps, (list, tuple)):
        raise ValueError("Workflow must contain a steps list.")

    definitions: list[dict[str, Any]] = []
    unmapped_steps: list[str] = []
    seen_ids: set[str] = set()
    mapped_step_ids: set[str] = set()
    if not raw_steps:
        unmapped_steps.append("workflow_has_no_steps")

    for index, step in enumerate(raw_steps):
        step_id = _read(step, "step_id") or _read(step, "id") or _read(step, "name")
        if not isinstance(step_id, str) or not step_id.strip():
            raise ValueError(f"Workflow step {index} requires a stable id or name.")
        step_id = step_id.strip()
        if step_id in seen_ids:
            raise ValueError(f"Duplicate workflow step id: {step_id}")
        seen_ids.add(step_id)

        task_name = _read(step, "runtime_task")
        if task_name is None:
            step_type = _read(step, "step_type", "action")
            if isinstance(step_type, str) and step_type.lower() == "trigger":
                continue
            unmapped_steps.append(step_id)
            continue
        if not isinstance(task_name, str) or task_name not in RUNTIME_TASK_SCHEMAS:
            raise ValueError(f"Workflow step {step_id} uses an unsupported client runtime task.")

        dependencies = _read(step, "depends_on", []) or []
        if not isinstance(dependencies, (list, tuple)) or not all(
            isinstance(item, str) and item.strip() for item in dependencies
        ):
            raise ValueError(f"Workflow step {step_id} has invalid dependencies.")
        if step_id in dependencies or any(item not in seen_ids for item in dependencies):
            raise ValueError(
                f"Workflow step {step_id} has a self-reference or forward/unknown dependency."
            )

        definitions.append({
            "step_id": step_id,
            "name": str(_read(step, "name", step_id)),
            "task_name": task_name,
            "payload_schema": RUNTIME_TASK_SCHEMAS[task_name],
            # Structural trigger steps are workflow metadata, not executable
            # runtime tasks, so they do not become task dependencies.
            "depends_on": [item for item in dependencies if item in mapped_step_ids],
            "requires_human_approval": bool(_read(step, "requires_human_approval", False)),
            "on_error": str(_read(step, "on_error", "Stop dependent actions and escalate.")),
        })
        mapped_step_ids.add(step_id)

    return {
        "schema_version": "1.0",
        "project_id": project_id,
        "project_code": project_code,
        "workflow_approved": True,
        "contract_status": "ready" if not unmapped_steps else "incomplete",
        "task_definitions": definitions,
        "unmapped_workflow_steps": unmapped_steps,
        "execution_enabled": False,
        "note": (
            "Declarative contract only. Runtime execution remains limited to "
            "the allowlisted handlers and requires a separately validated client package."
        ),
    }
