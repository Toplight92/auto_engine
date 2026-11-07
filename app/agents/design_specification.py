"""Specialized design specification generation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class UIDesignSpecification:
    """Structured specification for a UI/UX design project."""

    project_context: str
    target_users: List[str] = field(default_factory=list)
    user_goals: List[str] = field(default_factory=list)
    information_architecture: List[str] = field(default_factory=list)
    user_journeys: List[str] = field(default_factory=list)
    screens: List[str] = field(default_factory=list)
    components: List[str] = field(default_factory=list)
    interaction_states: List[str] = field(default_factory=list)
    responsive_behavior: List[str] = field(default_factory=list)
    accessibility_requirements: List[str] = field(default_factory=list)
    design_system: List[str] = field(default_factory=list)
    prototype_flows: List[str] = field(default_factory=list)
    originality_requirements: List[str] = field(default_factory=list)
    handoff_requirements: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)


class UIDesignSpecificationAgent:
    """Build a project-specific UI/UX design specification."""

    name = "ui_ux_design_specification"

    def generate(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
    ) -> UIDesignSpecification:
        intents = set(getattr(classification, "design_intents", []) or [])

        requirements = getattr(assessment, "domain_requirements", {}).get(
            "ui_ux_design",
            [],
        )

        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        specification = UIDesignSpecification(
            project_context=project_context,
            target_users=self._requirements(
                requirements,
                "target users",
            ),
            user_goals=self._requirements(
                requirements,
                "goals",
            ),
            information_architecture=self._requirements(
                requirements,
                "information architecture",
            ),
            user_journeys=self._requirements(
                requirements,
                "journeys",
            ),
            responsive_behavior=self._requirements(
                requirements,
                "responsive",
            ),
            accessibility_requirements=self._requirements(
                requirements,
                "accessibility",
            ),
            design_system=self._requirements(
                requirements,
                "design system",
            ),
            originality_requirements=[
                "Base design decisions on this project's users, product context, brand, and goals.",
                "Do not reuse unrelated project layouts or generic templates without contextual justification.",
                "Prefer deliberate design choices that solve the identified user and product problems.",
            ],
            handoff_requirements=[
                "Document screen behavior, component behavior, states, responsive rules, and implementation constraints.",
                "Keep design decisions traceable to requirements and user goals.",
            ],
            acceptance_criteria=[
                "Required user journeys are represented.",
                "Required screens and states are defined.",
                "Responsive and accessibility requirements are addressed.",
                "Design decisions are specific to the project context.",
                "The specification is complete enough for design production and implementation handoff.",
            ],
        )

        self._apply_intents(specification, intents)

        return specification

    @staticmethod
    def _requirements(
        requirements: List[str],
        keyword: str,
    ) -> List[str]:
        keyword = keyword.lower()
        return [
            requirement
            for requirement in requirements
            if keyword in requirement.lower()
        ]

    @staticmethod
    def _apply_intents(
        specification: UIDesignSpecification,
        intents: set[str],
    ) -> None:
        if "mobile_app" in intents:
            specification.screens.extend([
                "Define mobile screens around primary user tasks.",
                "Define touch targets, navigation behavior, and device-specific interaction patterns.",
            ])
            specification.responsive_behavior.append(
                "Define behavior across supported mobile screen sizes and orientations."
            )
            specification.intent_outputs["mobile_app"] = [
                "Mobile screen structure",
                "Touch interaction rules",
                "Mobile navigation behavior",
                "Device-state considerations",
            ]

        if "web_app" in intents:
            specification.screens.extend([
                "Define web-application screens around primary user workflows.",
                "Define browser, navigation, and responsive interaction behavior.",
            ])
            specification.intent_outputs["web_app"] = [
                "Web application screens",
                "Responsive behavior",
                "Browser interaction states",
            ]

        if "dashboard" in intents:
            specification.components.extend([
                "Define dashboard information hierarchy.",
                "Define tables, charts, filters, summaries, and drill-down behavior where required.",
            ])
            specification.intent_outputs["dashboard"] = [
                "Information hierarchy",
                "Data presentation components",
                "Filtering and drill-down behavior",
            ]

        if "user_flow" in intents:
            specification.user_journeys.extend([
                "Define primary journey paths.",
                "Define alternate, validation, interruption, and recovery paths.",
            ])
            specification.intent_outputs["user_flow"] = [
                "Primary user journeys",
                "Alternate paths",
                "Recovery paths",
            ]

        if "wireframe" in intents:
            specification.intent_outputs["wireframe"] = [
                "Low-fidelity screen structure",
                "Content hierarchy",
                "Navigation placement",
            ]

        if "prototype" in intents:
            specification.prototype_flows.extend([
                "Define the interactions and transitions that must be represented.",
                "Define prototype scenarios needed for review and usability validation.",
            ])
            specification.intent_outputs["prototype"] = [
                "Interactive prototype flows",
                "Required transitions",
                "Prototype test scenarios",
            ]

        if "redesign" in intents:
            specification.intent_outputs["redesign"] = [
                "Existing experience audit",
                "Known usability and interaction problems",
                "Required changes",
                "Behavior that must be preserved",
            ]

        if "design_system" in intents:
            specification.design_system.extend([
                "Define project-specific design tokens.",
                "Define reusable components, variants, states, and usage rules.",
                "Define consistency and governance requirements.",
            ])
            specification.intent_outputs["design_system"] = [
                "Design tokens",
                "Reusable components",
                "Component variants and states",
                "Usage rules",
            ]

        if "ux_research" in intents:
            specification.intent_outputs["ux_research"] = [
                "Research objectives",
                "Target-user evidence",
                "Task and behavior findings",
                "Design implications",
            ]

        if "usability" in intents:
            specification.acceptance_criteria.append(
                "Known usability risks and friction points are evaluated and addressed."
            )
            specification.intent_outputs["usability"] = [
                "Usability evaluation criteria",
                "Friction-point analysis",
                "Remediation requirements",
            ]

        if "general_ui_ux" in intents or not intents:
            specification.intent_outputs["general_ui_ux"] = [
                "Determine the appropriate UI/UX scope from the project context.",
                "Define the required design outputs before production.",
            ]
