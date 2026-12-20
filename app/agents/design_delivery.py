"""Specialized UI/UX design delivery and handoff for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class UIDesignDeliveryPackage:
    """Structured delivery package for a UI/UX design project."""

    project_id: str
    client_name: str
    status: str
    completed_artifacts: List[str] = field(default_factory=list)
    design_handoff_items: List[str] = field(default_factory=list)
    export_requirements: List[str] = field(default_factory=list)
    review_items: List[str] = field(default_factory=list)
    outstanding_items: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)
    exported_files: List[str] = field(default_factory=list)
    export_manifest: str | None = None


class UIDesignDeliveryAgent:
    """Prepare UI/UX design work for client handoff."""

    name = "ui_ux_design_delivery"

    def prepare(
        self,
        request: Any,
        project_id: str,
        classification: Any,
        specification: Any,
        qa_plan: Any,
        documentation: Any,
    ) -> UIDesignDeliveryPackage:
        """Prepare a design-specific delivery and handoff package."""

        client_name = (
            getattr(request, "client_name", None)
            or "Unknown Client"
        )

        completed_artifacts = [
            name
            for name, value in {
                "request": request,
                "classification": classification,
                "design_specification": specification,
                "design_qa": qa_plan,
                "design_documentation": documentation,
            }.items()
            if value is not None
        ]

        design_handoff_items = [
            "Approved user journeys and interaction flows.",
            "Final screen and component specifications.",
            "Design-system foundations and reusable components.",
            "Interaction states and responsive behavior.",
            "Accessibility requirements and validation results.",
            "Prototype or interactive design outputs where required.",
            "Implementation handoff specifications.",
        ]

        export_requirements = [
            "Provide required design exports in the agreed formats.",
            "Preserve required dimensions, resolution, and platform variants.",
            "Verify exported assets against the approved design specification.",
        ]

        review_items = [
            "Confirm project requirements are covered.",
            "Confirm usability and accessibility QA findings are resolved or documented.",
            "Confirm design-specific originality and project fit.",
            "Confirm client review and approval status.",
        ]

        outstanding_items = []

        if not getattr(specification, "screens", []):
            outstanding_items.append("Final screen specifications.")

        if not getattr(qa_plan, "acceptance_criteria", []):
            outstanding_items.append("Design QA acceptance criteria.")

        if not getattr(documentation, "handoff_summary", []):
            outstanding_items.append("Design handoff documentation.")

        risks = [
            "Final implementation should follow the approved design specification.",
            "Unresolved review findings may require design revisions before handoff.",
            "Platform or export constraints may require additional design variants.",
        ]

        intent_outputs: Dict[str, List[str]] = {}

        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        specification_outputs = getattr(
            specification,
            "intent_outputs",
            {},
        )

        documentation_outputs = getattr(
            documentation,
            "intent_outputs",
            {},
        )

        for intent in intents:
            intent_outputs[intent] = [
                *specification_outputs.get(intent, []),
                *documentation_outputs.get(intent, []),
            ]

        return UIDesignDeliveryPackage(
            project_id=project_id,
            client_name=client_name,
            status="ready_for_design_handoff",
            completed_artifacts=completed_artifacts,
            design_handoff_items=design_handoff_items,
            export_requirements=export_requirements,
            review_items=review_items,
            outstanding_items=outstanding_items,
            risks=risks,
            intent_outputs=intent_outputs,
        )
