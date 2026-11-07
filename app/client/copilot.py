"""Client and project copilot for Auto Engine.

The copilot helps the human custodian understand project progress,
pending decisions, risks, client questions, and next steps.

It does not directly contact clients or perform external actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.core.models import Project
from app.core.state import EngineState, engine_state


@dataclass
class CopilotReport:
    """Structured project guidance for the human custodian."""

    project_id: Optional[str]
    stage: str
    completed: List[str] = field(default_factory=list)
    current_work: str = ""
    pending_information: List[str] = field(default_factory=list)
    pending_decisions: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    custodian_guidance: List[str] = field(default_factory=list)
    client_message: str = ""
    next_steps: List[str] = field(default_factory=list)


class ClientCopilot:
    """Generate internal and client-facing project guidance."""

    name = "client_copilot"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def generate_report(self, project: Project) -> CopilotReport:
        """Generate a project status report."""

        completed = self._completed_stages(project.current_stage)

        pending_information = []
        pending_decisions = []
        risks = []
        custodian_guidance = []

        if not project.requirements:
            pending_information.append(
                "Complete and confirm the project requirements."
            )

        if not project.architecture:
            pending_information.append(
                "Confirm the proposed system architecture."
            )

        if not project.workflow:
            pending_information.append(
                "Confirm the automation workflow and business rules."
            )

        if not project.integrations:
            pending_information.append(
                "Confirm the required external applications and integrations."
            )

        if project.approvals:
            pending_decisions.append(
                "Review any outstanding project approval items."
            )

        if project.current_stage in {
            "requirements",
            "classification",
            "architecture",
        }:
            current_work = (
                f"Auto Engine is currently working through the "
                f"{project.current_stage} stage."
            )
        elif project.current_stage == "implementation":
            current_work = (
                "Auto Engine is working on the implementation design, "
                "workflow logic, and integration requirements."
            )
        elif project.current_stage == "qa":
            current_work = (
                "Auto Engine is testing the proposed automation, "
                "including functional, integration, security, and "
                "exception-handling behavior."
            )
        elif project.current_stage == "documentation":
            current_work = (
                "Auto Engine has completed the engineering planning "
                "pipeline and is preparing the project for review, "
                "handover, or the next delivery stage."
            )
        else:
            current_work = (
                f"Project is currently at the {project.current_stage} stage."
            )

        if project.current_stage in {
            "requirements",
            "architecture",
            "implementation",
        }:
            risks.append(
                "Incomplete client requirements may affect the final design."
            )

        if project.integrations:
            risks.append(
                "Provider-specific authentication, permissions, and API "
                "behavior must be verified before production deployment."
            )

        if project.current_stage == "documentation":
            next_steps = [
                "Review the generated engineering artifacts.",
                "Confirm any remaining client requirements or decisions.",
                "Complete required testing and client acceptance.",
                "Prepare the final delivery or deployment plan.",
            ]
        else:
            next_steps = [
                "Resolve outstanding requirements or decisions.",
                "Continue to the next engineering stage.",
                "Review the project output at the next milestone.",
            ]

        if pending_information:
            custodian_guidance.append(
                "Collect the outstanding information from the client "
                "before treating the affected design decisions as final."
            )

        if pending_decisions:
            custodian_guidance.append(
                "Obtain the required client or project-owner approvals "
                "before proceeding with affected actions."
            )

        if not pending_information and not pending_decisions:
            custodian_guidance.append(
                "No immediate client response is required unless a "
                "project-specific approval or business decision is pending."
            )

        client_message = self._build_client_message(
            project=project,
            current_work=current_work,
            next_steps=next_steps,
            pending_information=pending_information,
        )

        self.state.set_agent(self.name)
        self.state.set_action("client_copilot_report")

        return CopilotReport(
            project_id=project.project_id,
            stage=project.current_stage,
            completed=completed,
            current_work=current_work,
            pending_information=pending_information,
            pending_decisions=pending_decisions,
            risks=risks,
            custodian_guidance=custodian_guidance,
            client_message=client_message,
            next_steps=next_steps,
        )

    def _completed_stages(self, current_stage: str) -> List[str]:
        """Return pipeline stages completed before the current stage."""

        stages = (
            "intake",
            "requirements",
            "classification",
            "architecture",
            "implementation",
            "qa",
            "documentation",
            "client_update",
            "delivery",
        )

        if current_stage not in stages:
            return []

        index = stages.index(current_stage)
        return list(stages[:index])

    def _build_client_message(
        self,
        project: Project,
        current_work: str,
        next_steps: List[str],
        pending_information: List[str],
    ) -> str:
        """Build a professional client-facing progress update."""

        if project.current_stage == "documentation":
            message = (
                f"Hello {project.client_name},\n\n"
                "We've completed the initial engineering and planning "
                "work for your automation project. "
                f"{current_work} "
            )

            if pending_information:
                message += (
                    "Before finalizing the next stage, we still need to "
                    "confirm a few project details. "
                )
            else:
                message += (
                    "We are now moving toward final review, testing, "
                    "and delivery. "
                )

            message += (
                "We'll keep you informed of any decisions or approvals "
                "required before the system moves into its final stage."
            )

            return message

        return (
            f"Hello {project.client_name},\n\n"
            f"{current_work} "
            "We'll continue through the next engineering stage and "
            "will contact you when your input or approval is required."
        )


client_copilot = ClientCopilot()
