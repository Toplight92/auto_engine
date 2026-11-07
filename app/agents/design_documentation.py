"""Specialized UI/UX design documentation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class UIDesignDocumentationPackage:
    """Structured documentation package for a UI/UX design project."""

    project_title: str
    project_context: str
    design_summary: str
    user_summary: List[str] = field(default_factory=list)
    journey_summary: List[str] = field(default_factory=list)
    screen_summary: List[str] = field(default_factory=list)
    component_summary: List[str] = field(default_factory=list)
    interaction_summary: List[str] = field(default_factory=list)
    responsive_summary: List[str] = field(default_factory=list)
    accessibility_summary: List[str] = field(default_factory=list)
    design_system_summary: List[str] = field(default_factory=list)
    prototype_summary: List[str] = field(default_factory=list)
    qa_summary: List[str] = field(default_factory=list)
    originality_summary: List[str] = field(default_factory=list)
    handoff_summary: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)
    assumptions: List[str] = field(default_factory=list)


class UIDesignDocumentationAgent:
    """Document verified UI/UX design artifacts."""

    name = "ui_ux_design_documentation"

    def generate(
        self,
        request: Any,
        classification: Any,
        specification: Any,
        qa_plan: Any,
    ) -> UIDesignDocumentationPackage:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        project_context = getattr(
            specification,
            "project_context",
            getattr(request, "raw_request", ""),
        ).strip()

        project_title = (
            getattr(request, "client_name", None)
            or "Client"
        ) + " UI/UX Design Project"

        design_summary = (
            "UI/UX design documentation generated from the "
            "project-specific design specification and QA plan."
        )

        package = UIDesignDocumentationPackage(
            project_title=project_title,
            project_context=project_context,
            design_summary=design_summary,
            user_summary=[
                *getattr(specification, "target_users", []),
                *getattr(specification, "user_goals", []),
            ],
            journey_summary=[
                *getattr(specification, "information_architecture", []),
                *getattr(specification, "user_journeys", []),
            ],
            screen_summary=list(
                getattr(specification, "screens", [])
            ),
            component_summary=list(
                getattr(specification, "components", [])
            ),
            interaction_summary=list(
                getattr(specification, "interaction_states", [])
            ),
            responsive_summary=list(
                getattr(specification, "responsive_behavior", [])
            ),
            accessibility_summary=list(
                getattr(specification, "accessibility_requirements", [])
            ),
            design_system_summary=list(
                getattr(specification, "design_system", [])
            ),
            prototype_summary=list(
                getattr(specification, "prototype_flows", [])
            ),
            qa_summary=[
                *getattr(qa_plan, "requirement_checks", []),
                *getattr(qa_plan, "usability_checks", []),
                *getattr(qa_plan, "accessibility_checks", []),
                *getattr(qa_plan, "consistency_checks", []),
                *getattr(qa_plan, "originality_checks", []),
                *getattr(qa_plan, "handoff_checks", []),
                *getattr(qa_plan, "acceptance_criteria", []),
            ],
            originality_summary=list(
                getattr(specification, "originality_requirements", [])
            ),
            handoff_summary=list(
                getattr(specification, "handoff_requirements", [])
            ),
            assumptions=list(
                getattr(qa_plan, "risks", [])
            ),
        )

        for intent in intents:
            outputs = getattr(
                specification,
                "intent_outputs",
                {},
            ).get(intent, [])

            qa_outputs = getattr(
                qa_plan,
                "intent_checks",
                {},
            ).get(intent, [])

            package.intent_outputs[intent] = [
                *outputs,
                *qa_outputs,
            ]

        return package
