"""Workflow engineering agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.architect import ArchitecturePlan
from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class WorkflowStep:
    """One declarative workflow step; execution requires an explicit tool mapping."""

    name: str
    action: str
    step_type: str = "action"
    condition: Optional[str] = None
    requires_human_approval: bool = False
    on_error: Optional[str] = None
    tool_name: Optional[str] = None
    # Explicit mapping to a supported standalone client runtime handler.
    # This is never inferred from natural-language action text or tool_name.
    runtime_task: Optional[str] = None
    arguments: Dict[str, Any] = field(default_factory=dict)
    depends_on: List[str] = field(default_factory=list)


@dataclass
class WorkflowDefinition:
    """Structured automation workflow."""

    name: str
    trigger: str
    steps: List[WorkflowStep] = field(default_factory=list)
    exception_handling: List[str] = field(default_factory=list)
    completion_condition: str = ""
    logging_requirements: List[str] = field(default_factory=list)
    unmapped_tools: List[str] = field(default_factory=list)


class WorkflowEngineerAgent:
    """Convert an architecture plan into an executable workflow design."""

    name = "workflow_engineer"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def bind_execution_plan(self, workflow: WorkflowDefinition, execution_plan: Any) -> WorkflowDefinition:
        """Append explicit tool actions from a validated execution plan."""
        mapped_steps: List[WorkflowStep] = []
        previous: Optional[str] = None
        unmapped = list(getattr(execution_plan, "missing_tools", []) or [])
        for planned in list(getattr(execution_plan, "steps", []) or []):
            tool_name = getattr(planned, "tool_name", None)
            if not isinstance(tool_name, str) or not tool_name.strip():
                unmapped.append("execution_plan_step_without_tool_name")
                continue
            if tool_name == "workflow_engine":
                continue
            step_name = f"Execute {tool_name} {len(mapped_steps) + 1}"
            mapped_steps.append(WorkflowStep(
                name=step_name,
                action=getattr(planned, "description", "") or f"Execute registered tool {tool_name}.",
                step_type="tool_action",
                requires_human_approval=bool(getattr(planned, "requires_approval", False)),
                on_error="Stop dependent actions and escalate the failure.",
                tool_name=tool_name,
                arguments=dict(getattr(planned, "arguments", {}) or {}),
                depends_on=[previous] if previous else [],
            ))
            previous = step_name
        workflow.steps.extend(mapped_steps)
        workflow.unmapped_tools = list(dict.fromkeys(unmapped))
        return workflow

    def design(
        self,
        request: ClientRequest,
        architecture: ArchitecturePlan,
    ) -> WorkflowDefinition:
        """Create a structured workflow from an architecture plan."""

        workflow_name = f"{request.client_name or 'Client'} Automation Workflow"
        trigger = architecture.workflow_steps[0] if architecture.workflow_steps else "Receive automation trigger"

        steps: List[WorkflowStep] = [
            WorkflowStep(
                name="Receive Trigger",
                action=trigger,
                step_type="trigger",
                on_error="Log trigger failure and stop workflow.",
            ),
            WorkflowStep(
                name="Validate Input",
                action="Validate incoming data before processing.",
                step_type="validation",
                runtime_task="validate_required_fields",
                on_error="Record validation failure and route to exception handling.",
                depends_on=["Receive Trigger"],
            ),
        ]

        previous = "Validate Input"
        for workflow_step in architecture.workflow_steps[1:]:
            requires_approval = any(
                approval.lower() in workflow_step.lower()
                for approval in architecture.human_approval_points
            )
            steps.append(WorkflowStep(
                name=workflow_step,
                action=workflow_step,
                step_type="action",
                requires_human_approval=requires_approval,
                on_error="Log failure and route to exception handling.",
                depends_on=[previous],
            ))
            previous = workflow_step

        definition = WorkflowDefinition(
            name=workflow_name,
            trigger=trigger,
            steps=steps,
            exception_handling=[
                "Log workflow errors with enough context for troubleshooting.",
                "Retry recoverable failures only where safe and idempotent.",
                "Escalate unresolved or high-risk failures to a human.",
                "Stop dependent actions after critical errors.",
            ],
            logging_requirements=[
                "Record workflow start and completion.",
                "Record important actions and external integrations.",
                "Record validation failures and exceptions.",
                "Record human approval decisions where applicable.",
            ],
            completion_condition=(
                "Workflow completes only after every mapped action succeeds "
                "or the case is safely escalated."
            ),
        )
        self.state.set_agent(self.name)
        self.state.set_action("workflow_design")
        return definition


workflow_engineer_agent = WorkflowEngineerAgent()
