"""Structured UI/UX design artifact generation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class UIDesignArtifactPackage:
    """Structured design artifacts derived from a UI/UX specification."""

    project_context: str
    screens: List[str] = field(default_factory=list)
    components: List[str] = field(default_factory=list)
    interaction_states: List[str] = field(default_factory=list)
    responsive_rules: List[str] = field(default_factory=list)
    design_tokens: List[str] = field(default_factory=list)
    prototype_interactions: List[str] = field(default_factory=list)
    intent_artifacts: Dict[str, List[str]] = field(default_factory=dict)
    originality_constraints: List[str] = field(default_factory=list)


class UIDesignArtifactAgent:
    """Generate project-specific structured UI/UX design artifacts."""

    name = "ui_ux_design_artifact"

    def generate(
        self,
        request: Any,
        classification: Any,
        specification: Any,
    ) -> UIDesignArtifactPackage:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        package = UIDesignArtifactPackage(
            project_context=getattr(
                specification,
                "project_context",
                getattr(request, "raw_request", ""),
            ),
            screens=list(
                getattr(specification, "screens", []) or []
            ),
            components=list(
                getattr(specification, "components", []) or []
            ),
            interaction_states=list(
                getattr(specification, "interaction_states", []) or []
            ),
            responsive_rules=list(
                getattr(specification, "responsive_behavior", []) or []
            ),
            design_tokens=list(
                getattr(specification, "design_system", []) or []
            ),
            prototype_interactions=list(
                getattr(specification, "prototype_flows", []) or []
            ),
            originality_constraints=list(
                getattr(specification, "originality_requirements", []) or []
            ),
        )

        self._apply_intents(package, specification, intents)

        return package

    @staticmethod
    def _apply_intents(
        package: UIDesignArtifactPackage,
        specification: Any,
        intents: set[str],
    ) -> None:
        if "wireframe" in intents:
            package.intent_artifacts["wireframe"] = [
                "Low-fidelity screen structure",
                "Content hierarchy",
                "Navigation placement",
            ]

        if "prototype" in intents:
            package.intent_artifacts["prototype"] = [
                "Interactive transition definitions",
                "Prototype interaction states",
                "Review scenarios",
            ]

        if "dashboard" in intents:
            package.intent_artifacts["dashboard"] = [
                "Dashboard information hierarchy",
                "Data presentation structures",
                "Filtering and drill-down structures",
            ]

        if "mobile_app" in intents:
            package.intent_artifacts["mobile_app"] = [
                "Mobile screen structures",
                "Touch interaction definitions",
                "Mobile navigation structures",
            ]

        if "web_app" in intents:
            package.intent_artifacts["web_app"] = [
                "Web application screen structures",
                "Browser interaction definitions",
                "Responsive layout rules",
            ]

        if "redesign" in intents:
            package.intent_artifacts["redesign"] = [
                "Existing experience change areas",
                "Required behavior preservation",
                "Proposed experience changes",
            ]

        if "design_system" in intents:
            package.intent_artifacts["design_system"] = [
                "Design token definitions",
                "Reusable component definitions",
                "Component variants and states",
            ]

        if "ux_research" in intents:
            package.intent_artifacts["ux_research"] = [
                "Research-derived design implications",
                "Evidence-linked experience decisions",
            ]

        if "usability" in intents:
            package.intent_artifacts["usability"] = [
                "Usability evaluation targets",
                "Friction-point remediation targets",
            ]

        if "general_ui_ux" in intents or not intents:
            package.intent_artifacts["general_ui_ux"] = [
                "Project-specific design artifact set",
                "Required interface structures and behaviors",
            ]
