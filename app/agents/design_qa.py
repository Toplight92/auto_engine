"""Specialized UI/UX design quality assurance for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class UIDesignQACheck:
    """One UI/UX design quality check."""

    check_id: str
    name: str
    category: str
    objective: str
    expected_result: str
    priority: str = "medium"


@dataclass
class UIDesignQAPlan:
    """Structured quality-assurance plan for UI/UX design."""

    checks: List[UIDesignQACheck] = field(default_factory=list)
    requirement_checks: List[str] = field(default_factory=list)
    usability_checks: List[str] = field(default_factory=list)
    accessibility_checks: List[str] = field(default_factory=list)
    consistency_checks: List[str] = field(default_factory=list)
    originality_checks: List[str] = field(default_factory=list)
    handoff_checks: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    intent_checks: Dict[str, List[str]] = field(default_factory=dict)


class UIDesignQAAgent:
    """Evaluate a UI/UX design specification against project requirements."""

    name = "ui_ux_design_qa"

    def create_qa_plan(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        specification: Any,
    ) -> UIDesignQAPlan:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        checks = [
            UIDesignQACheck(
                check_id="UI-001",
                name="Requirement coverage",
                category="requirements",
                objective="Verify that the design specification addresses the project's stated requirements.",
                expected_result="Relevant requirements are represented in the specification.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-002",
                name="User-goal coverage",
                category="usability",
                objective="Verify that the specification supports the identified user goals and tasks.",
                expected_result="Primary user goals and tasks are represented.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-003",
                name="Journey coverage",
                category="usability",
                objective="Verify that required user journeys and relevant alternate paths are represented.",
                expected_result="Required journeys and applicable alternate or recovery paths are covered.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-004",
                name="Interaction-state coverage",
                category="interaction",
                objective="Verify that relevant interface states and interaction behavior are specified.",
                expected_result="Applicable loading, empty, success, error, validation, and disabled states are addressed.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-005",
                name="Responsive coverage",
                category="responsive",
                objective="Verify that supported screen sizes and platform contexts have defined behavior.",
                expected_result="Responsive or platform-specific behavior is addressed where applicable.",
                priority="medium",
            ),
            UIDesignQACheck(
                check_id="UI-006",
                name="Accessibility coverage",
                category="accessibility",
                objective="Verify that accessibility requirements are represented.",
                expected_result="Applicable accessibility requirements are addressed.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-007",
                name="Project-specific design",
                category="originality",
                objective="Verify that design decisions are derived from the project's own context.",
                expected_result="The specification contains project-specific design direction rather than unexplained generic reuse.",
                priority="high",
            ),
            UIDesignQACheck(
                check_id="UI-008",
                name="Implementation handoff",
                category="handoff",
                objective="Verify that implementation-relevant design behavior is documented.",
                expected_result="Required behavior, states, responsive rules, and constraints are documented for handoff.",
                priority="medium",
            ),
        ]

        plan = UIDesignQAPlan(
            checks=checks,
            requirement_checks=[
                "Verify required design scope is represented.",
                "Verify identified user goals and tasks are covered.",
                "Verify required content and information are represented.",
            ],
            usability_checks=[
                "Verify primary journeys support the intended user goals.",
                "Verify interaction decisions support clear task completion.",
                "Verify known usability risks are addressed when supplied.",
            ],
            accessibility_checks=[
                "Verify accessibility requirements are explicitly addressed.",
                "Verify inclusive interaction requirements are considered for supported users and platforms.",
            ],
            consistency_checks=[
                "Verify component and interaction rules remain internally consistent.",
                "Verify design-system decisions are applied consistently where a design system is required.",
            ],
            originality_checks=[
                "Verify design decisions are specific to the project context.",
                "Verify unrelated templates or repeated patterns are not reused without contextual justification.",
            ],
            handoff_checks=[
                "Verify screen behavior and interaction states are documented.",
                "Verify responsive and platform behavior is documented.",
                "Verify implementation constraints and dependencies are captured where required.",
            ],
            acceptance_criteria=[
                "Required user goals and journeys are represented.",
                "Required screens and relevant states are covered.",
                "Responsive and accessibility requirements are addressed.",
                "Design decisions are specific to the project context.",
                "The specification is sufficiently complete for design production and handoff.",
            ],
            risks=[
                "Incomplete requirements may create design coverage gaps.",
                "Unvalidated user assumptions may affect usability decisions.",
                "Platform-specific behavior may require additional validation.",
            ],
        )

        self._apply_intents(plan, intents)

        return plan

    @staticmethod
    def _apply_intents(
        plan: UIDesignQAPlan,
        intents: set[str],
    ) -> None:
        if "mobile_app" in intents:
            plan.intent_checks["mobile_app"] = [
                "Verify touch targets and mobile navigation are appropriate.",
                "Verify supported mobile screen sizes and device states are addressed.",
            ]

        if "web_app" in intents:
            plan.intent_checks["web_app"] = [
                "Verify browser and responsive behavior is represented.",
                "Verify web-application navigation and interaction states are covered.",
            ]

        if "dashboard" in intents:
            plan.intent_checks["dashboard"] = [
                "Verify information hierarchy supports the dashboard's primary tasks.",
                "Verify tables, charts, filters, summaries, and drill-down behavior are covered where required.",
            ]

        if "user_flow" in intents:
            plan.intent_checks["user_flow"] = [
                "Verify primary user journeys are represented.",
                "Verify alternate, validation, interruption, and recovery paths are addressed.",
            ]

        if "wireframe" in intents:
            plan.intent_checks["wireframe"] = [
                "Verify low-fidelity structure communicates content hierarchy and navigation.",
            ]

        if "prototype" in intents:
            plan.intent_checks["prototype"] = [
                "Verify required prototype interactions and transitions are represented.",
                "Verify prototype scenarios are sufficient for review and usability validation.",
            ]

        if "redesign" in intents:
            plan.intent_checks["redesign"] = [
                "Verify the existing experience and identified problems are considered.",
                "Verify required existing behavior is preserved where specified.",
                "Verify proposed changes address the documented redesign objectives.",
            ]

        if "design_system" in intents:
            plan.intent_checks["design_system"] = [
                "Verify design tokens and reusable components are defined where required.",
                "Verify component variants, states, and usage rules are consistent.",
            ]

        if "ux_research" in intents:
            plan.intent_checks["ux_research"] = [
                "Verify design implications are traceable to available user research evidence.",
                "Verify assumptions are distinguished from validated findings.",
            ]

        if "usability" in intents:
            plan.intent_checks["usability"] = [
                "Verify identified friction points have evaluation criteria.",
                "Verify usability findings have corresponding remediation requirements where applicable.",
            ]

        if "general_ui_ux" in intents or not intents:
            plan.intent_checks["general_ui_ux"] = [
                "Verify the QA scope matches the project's actual UI/UX deliverables.",
            ]
