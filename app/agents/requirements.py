"""Requirements analysis agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state
from app.agents.domain_requirements import (
    requirement_areas_for_intents,
    schemas_for_categories,
)


@dataclass
class RequirementsAssessment:
    """Structured result of an initial requirements assessment."""

    known_requirements: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)
    questions_for_client: List[str] = field(default_factory=list)
    requires_human_input: bool = False
    domain_requirements: dict[str, list[str]] = field(default_factory=dict)


class RequirementsAgent:
    """Analyze a client request and identify missing requirements."""

    name = "requirements"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def enrich_for_classification(
        self,
        assessment: RequirementsAssessment,
        categories: List[str],
        design_intents: Optional[List[str]] = None,
        provider_account_owner: Optional[str] = None,
    ) -> RequirementsAssessment:
        """Add domain-specific requirements after classification.

        The schema is data-driven so new domains can be added without
        changing the core requirements-analysis algorithm.
        """

        for schema in schemas_for_categories(categories):
            selected_areas = schema.areas

            if (
                schema.category in {"ui_ux_design", "digital_marketing"}
                and design_intents is not None
            ):
                selected_areas = requirement_areas_for_intents(
                    schema.category,
                    design_intents,
                )

            questions = list(selected_areas.values())

            assessment.domain_requirements[schema.category] = questions

            for label, question in selected_areas.items():
                requirement_label = f"{schema.category}:{label}"

                if requirement_label not in assessment.missing_information:
                    assessment.missing_information.append(
                        requirement_label
                    )

                if question not in assessment.questions_for_client:
                    assessment.questions_for_client.append(question)

        provider_backed_categories = {
            "ui_ux_design", "figma_automation", "interior_design",
            "coohom_automation", "3d_visualization", "cad_design",
            "graphic_design", "digital_marketing", "web_design",
        }
        if provider_backed_categories.intersection(categories):
            requirement_label = "provider_account_owner"
            if provider_account_owner in {"engine_owner", "client"}:
                assessment.known_requirements.append(
                    f"Provider account owner selected: {provider_account_owner}."
                )
                if requirement_label in assessment.missing_information:
                    assessment.missing_information.remove(requirement_label)
            else:
                if requirement_label not in assessment.missing_information:
                    assessment.missing_information.append(requirement_label)
                question = (
                    "Which account should be used for the required external provider work: "
                    "the Auto Engine owner's account, or the client's own account?"
                )
                if question not in assessment.questions_for_client:
                    assessment.questions_for_client.append(question)

        assessment.requires_human_input = bool(
            assessment.missing_information
        )

        return assessment


    def analyze(self, request: ClientRequest) -> RequirementsAssessment:
        """Perform an initial deterministic requirements assessment."""

        description = request.raw_request.strip()

        known_requirements = []
        missing_information = []
        questions_for_client = []

        if description:
            known_requirements.append(
                "Client has provided a project description."
            )
        else:
            missing_information.append("Project description")
            questions_for_client.append(
                "What would you like the automation system to accomplish?"
            )

        if request.client_name:
            known_requirements.append(
                f"Client identified as {request.client_name}."
            )
        else:
            missing_information.append("Client name")
            questions_for_client.append(
                "What is the name of the client or business?"
            )

        discovery_questions = [
            (
                "Desired outcome",
                "What specific result should the automation produce?",
            ),
            (
                "Current process",
                "How is this process currently handled?",
            ),
            (
                "Applications",
                "Which applications or platforms are currently involved?",
            ),
            (
                "Trigger",
                "What event should start the automation?",
            ),
            (
                "Expected actions",
                "What should happen after the automation is triggered?",
            ),
            (
                "Exceptions",
                "What situations should be handled differently or escalated to a human?",
            ),
        ]

        for label, question in discovery_questions:
            missing_information.append(label)
            questions_for_client.append(question)

        assessment = RequirementsAssessment(
            known_requirements=known_requirements,
            missing_information=missing_information,
            questions_for_client=questions_for_client,
            requires_human_input=bool(missing_information),
        )

        self.state.set_agent(self.name)
        self.state.set_action("requirements_analysis")

        return assessment


requirements_agent = RequirementsAgent()
