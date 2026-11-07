"""Execution planning layer for Auto Engine."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.execution_plan import ExecutionPlan, ToolExecutionStep
from app.core.models import Project
from app.core.state import EngineState, engine_state
from app.tools.registry import ToolRegistry, tool_registry
from app.tools.selector import ToolSelectionResult


class ExecutionPlanner:
    """Convert selected tools into a controlled execution plan."""

    name = "execution_planner"

    def __init__(
        self,
        state: Optional[EngineState] = None,
        registry: Optional[ToolRegistry] = None,
    ) -> None:
        self.state = state or engine_state
        self.registry = registry or tool_registry

    def plan(
        self,
        project: Project,
        tool_selection: ToolSelectionResult,
        *,
        tool_arguments: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> ExecutionPlan:
        """Create execution steps without executing any tools."""

        self.state.set_agent(self.name)
        self.state.set_action("execution_plan")

        tool_arguments = tool_arguments or {}

        steps = []
        missing_tools = []
        notes = []

        for tool in tool_selection.selected_tools:
            arguments = dict(tool_arguments.get(tool.name, {}))

            registered_tool = self.registry.get(tool.name)

            if registered_tool is None:
                missing_tools.append(tool.name)
                continue

            steps.append(
                ToolExecutionStep(
                    tool_name=tool.name,
                    arguments=arguments,
                    requires_approval=registered_tool.requires_approval,
                    description=(
                        f"Execute selected tool '{tool.name}' "
                        f"for project '{project.project_id}'."
                    ),
                )
            )

        if tool_selection.missing_capabilities:
            missing_tools.extend(
                f"capability:{capability}"
                for capability in tool_selection.missing_capabilities
            )

        if not steps and not missing_tools:
            notes.append("No tools were selected for execution.")

        return ExecutionPlan(
            steps=steps,
            missing_tools=missing_tools,
            notes=notes,
        )


execution_planner = ExecutionPlanner()
