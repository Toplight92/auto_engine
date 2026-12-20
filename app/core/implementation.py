"""Controlled implementation engine for the Auto Engine pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from app.core.execution_plan import ExecutionPlan
from app.core.models import Project
from app.core.state import EngineState, engine_state
from app.memory.project_memory import ProjectMemory
from app.tools.executor import ToolApproval, ToolExecutor, ToolExecutionResult, tool_executor
from app.tools.selector import ToolSelectionResult


@dataclass
class ImplementationResult:
    """Structured result from an implementation attempt."""

    project_id: str
    success: bool
    status: str
    implemented_tools: List[str] = field(default_factory=list)
    pending_tools: List[str] = field(default_factory=list)
    approval_required_tools: List[str] = field(default_factory=list)
    failed_tools: List[str] = field(default_factory=list)
    results: List[Dict[str, Any]] = field(default_factory=list)
    execution_context: Dict[str, Any] = field(default_factory=dict)
    message: str = ""


class ImplementationEngine:
    """Coordinate controlled implementation through registered tools."""

    name = "implementation"

    def __init__(
        self,
        state: Optional[EngineState] = None,
        project_memory: Optional[ProjectMemory] = None,
        tool_executor_instance: Optional[ToolExecutor] = None,
    ) -> None:
        self.state = state or engine_state
        self.project_memory = project_memory or ProjectMemory()
        self.tool_executor = tool_executor_instance or tool_executor

    def implement(
        self,
        project: Project,
        tool_selection: ToolSelectionResult,
        *,
        approval: ToolApproval | None = None,
        tool_arguments: Optional[Dict[str, Dict[str, Any]]] = None,
        execution_context: Optional[Dict[str, Any]] = None,
        execution_plan: Optional[ExecutionPlan] = None,
    ) -> ImplementationResult:
        """Attempt controlled implementation of the selected tools."""

        self.state.set_agent(self.name)
        self.state.set_action("implementation_attempt")

        implemented_tools: List[str] = []
        pending_tools: List[str] = []
        approval_required_tools: List[str] = []
        failed_tools: List[str] = []
        results: List[Dict[str, Any]] = []
        tool_arguments = tool_arguments or {}
        execution_context = execution_context or {}

        selected_tool_requirements = {
            tool.name: tool.requires_approval
            for tool in tool_selection.selected_tools
        }

        if execution_plan is not None:
            planned_steps = execution_plan.steps
        else:
            planned_steps = [
                {
                    "tool_name": tool.name,
                    "arguments": tool_arguments.get(tool.name, {}),
                    "requires_approval": tool.requires_approval,
                }
                for tool in tool_selection.selected_tools
            ]

        for planned_step in planned_steps:
            if isinstance(planned_step, dict):
                tool_name = planned_step["tool_name"]
                arguments = planned_step.get("arguments", {})
                requires_approval = planned_step.get(
                    "requires_approval",
                    False,
                )
            else:
                tool_name = planned_step.tool_name
                arguments = planned_step.arguments
                requires_approval = planned_step.requires_approval

            # A plan may require approval, but it must never be able
            # to weaken an approval requirement declared by the tool.
            requires_approval = (
                requires_approval
                or selected_tool_requirements.get(tool_name, False)
            )

            if requires_approval and (
                approval is None or not approval.is_valid_for(tool_name)
            ):
                approval_required_tools.append(tool_name)
                pending_tools.append(tool_name)

                results.append(
                    {
                        "tool_name": tool_name,
                        "success": False,
                        "status": "approval_required",
                        "error": (
                            "Human approval is required before this tool "
                            "can execute."
                        ),
                    }
                )
                continue

            if not self.tool_executor.has_implementation(tool_name):
                pending_tools.append(tool_name)

                results.append(
                    {
                        "tool_name": tool_name,
                        "success": False,
                        "status": "implementation_unavailable",
                        "error": (
                            "No callable implementation is registered "
                            "for this tool."
                        ),
                    }
                )
                continue

            execution: ToolExecutionResult = self.tool_executor.execute(
                tool_name,
                approval=approval,
                **arguments,
            )

            output_status = str(execution.output.get("status", "")).upper() if isinstance(execution.output, dict) else ""
            is_dry_run = (
                execution.success and isinstance(execution.output, dict)
                and (execution.output.get("dry_run") is True or output_status == "DRY_RUN_READY")
            )
            is_pending = output_status == "PENDING"
            result_data = {
                "tool_name": execution.tool_name,
                "success": execution.success and not is_dry_run,
                "status": "dry_run_ready" if is_dry_run else ("pending" if is_pending else ("executed" if execution.success else "failed")),
                "output": execution.output,
                "error": execution.error,
                "requires_approval": execution.requires_approval,
                "approval_granted": execution.approval_granted,
                "metadata": execution.metadata,
            }

            results.append(result_data)

            if is_dry_run or is_pending:
                pending_tools.append(tool_name)
            elif execution.success:
                implemented_tools.append(tool_name)
            else:
                failed_tools.append(tool_name)

        if tool_selection.missing_capabilities:
            pending_tools.extend(
                f"capability:{capability}"
                for capability in tool_selection.missing_capabilities
            )

        if failed_tools:
            status = "PARTIAL_FAILURE"
            success = False
            message = "One or more selected tools failed during implementation."
        elif approval_required_tools or pending_tools:
            status = "PENDING"
            success = False
            message = (
                "Implementation is pending because required tools are "
                "awaiting approval or available implementations."
            )
        else:
            status = "IMPLEMENTED"
            success = True
            message = "Selected tools were implemented successfully."

        result = ImplementationResult(
            project_id=project.project_id,
            success=success,
            status=status,
            implemented_tools=implemented_tools,
            pending_tools=pending_tools,
            approval_required_tools=approval_required_tools,
            failed_tools=failed_tools,
            results=results,
            execution_context=execution_context,
            message=message,
        )

        # Persist only an audit-safe projection. The full result remains
        # available to the caller, but tool output and execution context may
        # contain sensitive provider data, file contents, tokens, or secrets.
        persisted_result = asdict(result)
        persisted_result.pop("execution_context", None)

        for persisted_step in persisted_result.get("results", []):
            if isinstance(persisted_step, dict) and "output" in persisted_step:
                persisted_step["output"] = "[redacted_for_persistence]"

        project.agent_outputs["implementation"] = persisted_result

        self.project_memory.record_event(
            project.project_id,
            event_type="implementation_attempt",
            details=persisted_result,
        )

        return result


implementation_engine = ImplementationEngine()
