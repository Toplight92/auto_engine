"""Controlled execution of explicitly mapped workflow steps."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Mapping, Optional

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.tools.executor import ToolExecutor


@dataclass
class WorkflowRunResult:
    """Auditable outcome of one workflow run."""

    success: bool
    status: str
    workflow_name: str
    dry_run: bool
    completed_steps: list[str] = field(default_factory=list)
    pending_steps: list[str] = field(default_factory=list)
    failed_step: Optional[str] = None
    step_results: list[Dict[str, Any]] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class WorkflowRunner:
    """Run only explicit, registered tool actions; never interpret free text as code."""

    def __init__(self, executor: Optional["ToolExecutor"] = None) -> None:
        if executor is None:
            from app.tools.executor import tool_executor
            executor = tool_executor
        self.executor = executor

    def run(
        self,
        workflow: Any,
        *,
        project_id: str = "",
        approvals: Optional[Mapping[str, Any]] = None,
        dry_run: bool = True,
        stop_on_failure: bool = True,
    ) -> WorkflowRunResult:
        approvals = approvals or {}
        name = str(getattr(workflow, "name", "Unnamed workflow"))
        steps = list(getattr(workflow, "steps", []) or [])
        unmapped_tools = list(getattr(workflow, "unmapped_tools", []) or [])
        if unmapped_tools:
            return WorkflowRunResult(
                success=False, status="PENDING", workflow_name=name,
                dry_run=dry_run,
                pending_steps=[f"unmapped:{item}" for item in unmapped_tools],
                message="Workflow was not run because the execution plan contains unmapped tools or capabilities.",
            )
        completed: list[str] = []
        pending: list[str] = []
        results: list[Dict[str, Any]] = []
        executable_count = 0

        for index, step in enumerate(steps):
            step_name = str(getattr(step, "name", "") or f"step_{index + 1}")
            tool_name = getattr(step, "tool_name", None)
            if not tool_name:
                results.append({
                    "step": step_name,
                    "status": "design_only",
                    "message": "This step has no explicit tool_name and was not executed.",
                })
                continue

            executable_count += 1
            if tool_name == "workflow_engine":
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "nested_workflow_not_allowed",
                })
                if stop_on_failure:
                    break
                continue

            if not isinstance(tool_name, str) or not tool_name.strip():
                pending.append(step_name)
                results.append({"step": step_name, "status": "invalid_tool"})
                if stop_on_failure:
                    break
                continue

            tool = self.executor.registry.get(tool_name)
            if tool is None or not tool.enabled or not self.executor.has_implementation(tool_name):
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "tool_unavailable",
                })
                if stop_on_failure:
                    break
                continue

            if str(tool.metadata.get("production_ready", "")).lower() not in {"true", "yes", "1"}:
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "not_production_ready",
                    "execution_status": tool.metadata.get("execution_status", "unverified"),
                })
                if stop_on_failure:
                    break
                continue

            dependencies = list(getattr(step, "depends_on", []) or [])
            if any(dependency not in completed for dependency in dependencies):
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "dependency_not_completed",
                    "dependencies": dependencies,
                })
                if stop_on_failure:
                    break
                continue

            approval_required = bool(
                getattr(step, "requires_human_approval", False)
                or tool.requires_approval
            )
            approval = approvals.get(tool_name)
            approval_validator = getattr(approval, "is_valid_for", None)
            if approval_required and (
                approval is None
                or not callable(approval_validator)
                or not approval_validator(tool_name)
            ):
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "approval_required",
                })
                if stop_on_failure:
                    break
                continue

            if dry_run:
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "ready",
                    "requires_approval": approval_required,
                })
                continue

            arguments = getattr(step, "arguments", {}) or {}
            if not isinstance(arguments, dict):
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "invalid_arguments",
                })
                if stop_on_failure:
                    break
                continue

            safe_arguments = dict(arguments)
            safe_arguments.setdefault("execution_context", {"project_id": project_id})
            execution = self.executor.execute(
                tool_name,
                approval=approval,
                **safe_arguments,
            )
            output = execution.output
            output_status = str(output.get("status", "")).strip().lower() if isinstance(output, dict) else ""
            execution_mode = str(output.get("execution_mode", "")).strip().lower() if isinstance(output, dict) else ""
            output_success = (
                output is not None
                and not (isinstance(output, dict) and output.get("success") is False)
                and output_status not in {"failed", "error", "simulated", "reference", "pending"}
                and execution_mode not in {"simulation", "simulated", "reference"}
            )
            verified = bool(execution.success and output_success)
            if verified:
                completed.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "completed",
                    "verified": True,
                    "output": output,
                    "provider_contacted": bool(
                        isinstance(output, dict) and output.get("provider_contacted")
                    ),
                })
            else:
                pending.append(step_name)
                results.append({
                    "step": step_name,
                    "tool_name": tool_name,
                    "status": "failed",
                    "verified": False,
                    "error": execution.error or "Tool output reported failure.",
                })
                if stop_on_failure:
                    break

        if executable_count == 0:
            return WorkflowRunResult(
                success=False,
                status="NO_EXECUTABLE_STEPS",
                workflow_name=name,
                dry_run=dry_run,
                step_results=results,
                message="Workflow contains no steps mapped to registered tools.",
            )

        if pending:
            status = "PENDING" if all(
                item.get("status") in {"approval_required", "tool_unavailable", "not_production_ready", "ready"}
                for item in results if item.get("status") != "design_only"
            ) else "FAILED"
            return WorkflowRunResult(
                success=False,
                status=status,
                workflow_name=name,
                dry_run=dry_run,
                completed_steps=completed,
                pending_steps=pending,
                failed_step=next(
                    (item["step"] for item in results if item.get("status") == "failed"),
                    None,
                ),
                step_results=results,
                message="Workflow did not complete; unresolved or failed steps remain.",
            )

        if dry_run:
            return WorkflowRunResult(
                success=True,
                status="DRY_RUN_READY",
                workflow_name=name,
                dry_run=True,
                step_results=results,
                message="All executable steps are mapped and pass readiness and approval checks; no actions were executed.",
            )

        return WorkflowRunResult(
            success=True,
            status="COMPLETED",
            workflow_name=name,
            dry_run=False,
            completed_steps=completed,
            step_results=results,
            message="All executed steps returned successful, independently checked results.",
        )
