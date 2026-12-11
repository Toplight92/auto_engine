"""Specialized Interior Design delivery and handoff for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class InteriorDesignDeliveryPackage:
    """Structured delivery package for an Interior Design project."""

    project_id: str
    client_name: str
    status: str
    completed_artifacts: List[str] = field(default_factory=list)
    design_handoff_items: List[str] = field(default_factory=list)
    visualization_requirements: List[str] = field(default_factory=list)
    professional_tool_requirements: List[str] = field(default_factory=list)
    review_items: List[str] = field(default_factory=list)
    outstanding_items: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)
    exported_files: List[str] = field(default_factory=list)
    export_manifest: str | None = None


class InteriorDesignDeliveryAgent:
    """Prepare Interior Design work for client and professional-tool handoff."""

    name = "interior_design_delivery"

    def prepare(
        self,
        request: Any,
        project_id: str,
        classification: Any,
        specification: Any,
        qa_plan: Any,
        documentation: Any,
    ) -> InteriorDesignDeliveryPackage:
        """Prepare an Interior Design-specific delivery and handoff package."""

        client_name = (
            getattr(request, "client_name", None)
            or "Unknown Client"
        )

        completed_artifacts = [
            name
            for name, value in {
                "request": request,
                "classification": classification,
                "interior_design_specification": specification,
                "interior_design_qa": qa_plan,
                "interior_design_documentation": documentation,
            }.items()
            if value is not None
        ]

        design_handoff_items = [
            "Approved project-specific Interior Design concept and design direction.",
            "Space planning, zoning, circulation, and furniture-layout specifications.",
            "Furniture, materials, finishes, color, lighting, and architectural-detail specifications.",
            "Project-specific Mood Board covering atmosphere, style, colors, materials, furniture, lighting, and details.",
            "Elements to avoid where they would create generic or template-driven results.",
            "Existing-condition and measurement documentation where applicable.",
            "Review, revision, and client-approval requirements.",
        ]

        visualization_requirements = list(
            getattr(specification, "visual_outputs", [])
        )

        if not visualization_requirements:
            visualization_requirements = [
                "Generate the visual outputs required by the approved Interior Design specification.",
                "Validate visual outputs against the approved design direction and QA criteria.",
            ]

        professional_tool_requirements = list(
            getattr(specification, "platform_requirements", [])
        )

        professional_tool_requirements.extend([
            "Use only authorized and supported professional design or visualization platforms.",
            "Coohom, Revit, AutoCAD, 3D visualization, or similar platforms remain external execution surfaces.",
            "Do not claim external rendering, modeling, CAD creation, or platform execution without verified evidence.",
        ])

        review_items = [
            "Confirm Interior Design requirements are covered.",
            "Confirm spatial, functional, furniture, materials, finishes, lighting, and architectural requirements are addressed.",
            "Confirm the Mood Board is project-specific and aligned with the approved design direction.",
            "Confirm originality and project fit, including avoidance of generic or template-driven solutions.",
            "Confirm QA acceptance criteria are satisfied or unresolved findings are documented.",
            "Confirm client review and approval status.",
        ]

        outstanding_items: List[str] = []

        if not getattr(specification, "mood_board", []):
            outstanding_items.append(
                "Project-specific Mood Board content."
            )

        if not getattr(specification, "visual_outputs", []):
            outstanding_items.append(
                "Final visualization-output requirements."
            )

        if not getattr(qa_plan, "acceptance_criteria", []):
            outstanding_items.append(
                "Interior Design QA acceptance criteria."
            )

        if not getattr(documentation, "delivery_summary", []):
            outstanding_items.append(
                "Interior Design delivery documentation."
            )

        risks = [
            "External professional-platform execution must use authorized integration methods.",
            "Missing measurements or existing-condition information may require design revisions.",
            "Unresolved QA or client-review findings may require revisions before handoff.",
            "Visualization or export constraints may require additional output variants.",
            "Mood Board content should remain project-specific and must not become a generic template.",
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

        return InteriorDesignDeliveryPackage(
            project_id=project_id,
            client_name=client_name,
            status="ready_for_interior_handoff",
            completed_artifacts=completed_artifacts,
            design_handoff_items=design_handoff_items,
            visualization_requirements=visualization_requirements,
            professional_tool_requirements=professional_tool_requirements,
            review_items=review_items,
            outstanding_items=outstanding_items,
            risks=risks,
            intent_outputs=intent_outputs,
        )
