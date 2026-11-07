"""Documentation agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.agents.architect import ArchitecturePlan
from app.agents.integration_engineer import IntegrationPlan
from app.agents.qa_engineer import QAPlan
from app.agents.workflow_engineer import WorkflowDefinition
from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class DocumentationPackage:
    """Professional documentation package for an automation project."""

    project_title: str
    executive_summary: str
    architecture_summary: str
    workflow_summary: List[str] = field(default_factory=list)
    integration_summary: List[str] = field(default_factory=list)
    testing_summary: List[str] = field(default_factory=list)
    security_summary: List[str] = field(default_factory=list)
    handover_steps: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)


class DocumentationAgent:
    """Generate documentation from verified project artifacts."""

    name = "documentation"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def generate(
        self,
        request: ClientRequest,
        architecture: ArchitecturePlan,
        workflow: WorkflowDefinition,
        integration_plan: IntegrationPlan,
        qa_plan: QAPlan,
    ) -> DocumentationPackage:
        """Generate a structured project documentation package."""

        project_title = (
            request.client_name or "Client"
        ) + " Automation Project"

        executive_summary = (
            f"This project is designed to automate the following business "
            f"requirement: {request.raw_request.strip()}"
        )

        architecture_summary = (
            f"The proposed architecture contains "
            f"{len(architecture.components)} major components and "
            f"{len(architecture.integrations)} planned integrations."
        )

        workflow_summary = [
            f"Trigger: {workflow.trigger}",
            *[
                f"{index}. {step.name} — {step.action}"
                for index, step in enumerate(workflow.steps, start=1)
            ],
            f"Completion: {workflow.completion_condition}",
        ]

        integration_summary = [
            (
                f"{integration.system}: "
                f"{integration.integration_type} integration; "
                f"authentication: {integration.authentication}."
            )
            for integration in integration_plan.integrations
        ]

        testing_summary = [
            f"{len(qa_plan.test_cases)} planned test cases.",
            f"{len(qa_plan.security_checks)} security checks.",
            f"{len(qa_plan.regression_checks)} regression checks.",
            f"{len(qa_plan.acceptance_criteria)} acceptance criteria.",
        ]

        security_summary = [
            *architecture.security_considerations,
            *integration_plan.global_security_requirements,
        ]

        handover_steps = [
            "Confirm final requirements and approved scope.",
            "Confirm external platforms and integration credentials.",
            "Review and execute the QA test plan.",
            "Complete user acceptance testing where required.",
            "Document final configuration and operational procedures.",
            "Provide client handover and support instructions.",
        ]

        assumptions = [
            *architecture.assumptions,
            *integration_plan.assumptions,
            *qa_plan.risks,
        ]

        package = DocumentationPackage(
            project_title=project_title,
            executive_summary=executive_summary,
            architecture_summary=architecture_summary,
            workflow_summary=workflow_summary,
            integration_summary=integration_summary,
            testing_summary=testing_summary,
            security_summary=security_summary,
            handover_steps=handover_steps,
            assumptions=assumptions,
        )

        self.state.set_agent(self.name)
        self.state.set_action("documentation_generation")

        return package


documentation_agent = DocumentationAgent()
