"""Specialized Interior Design documentation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class InteriorDesignDocumentationPackage:
    """Structured documentation package for an Interior Design project."""

    project_context: str
    project_summary: List[str] = field(default_factory=list)
    space_summary: List[str] = field(default_factory=list)
    users_lifestyle_summary: List[str] = field(default_factory=list)
    functional_summary: List[str] = field(default_factory=list)
    existing_conditions_summary: List[str] = field(default_factory=list)
    measurements_summary: List[str] = field(default_factory=list)
    design_concept_summary: List[str] = field(default_factory=list)
    space_planning_summary: List[str] = field(default_factory=list)
    furniture_summary: List[str] = field(default_factory=list)
    materials_finishes_summary: List[str] = field(default_factory=list)
    lighting_summary: List[str] = field(default_factory=list)
    color_palette_summary: List[str] = field(default_factory=list)
    architectural_elements_summary: List[str] = field(default_factory=list)
    mood_board_summary: List[str] = field(default_factory=list)
    visual_outputs_summary: List[str] = field(default_factory=list)
    platform_handoff_summary: List[str] = field(default_factory=list)
    originality_summary: List[str] = field(default_factory=list)
    qa_summary: List[str] = field(default_factory=list)
    review_summary: List[str] = field(default_factory=list)
    delivery_summary: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)
    assumptions: List[str] = field(default_factory=list)


class InteriorDesignDocumentationAgent:
    """Generate project-specific Interior Design documentation."""

    name = "interior_design_documentation"

    def generate(
        self,
        request: Any,
        classification: Any,
        specification: Any,
        qa_plan: Any,
    ) -> InteriorDesignDocumentationPackage:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        project_context = getattr(
            specification,
            "project_context",
            getattr(request, "raw_request", ""),
        ).strip()

        package = InteriorDesignDocumentationPackage(
            project_context=project_context,
            project_summary=[
                "Document the property's purpose, room or space scope, users, lifestyle, and project objectives.",
                "Summarize the project-specific Interior Design concept and the reasoning behind its major design decisions.",
            ],
            space_summary=list(
                getattr(specification, "space_scope", [])
            ),
            users_lifestyle_summary=list(
                getattr(specification, "users_lifestyle", [])
            ),
            functional_summary=list(
                getattr(specification, "functional_requirements", [])
            ),
            existing_conditions_summary=list(
                getattr(specification, "existing_conditions", [])
            ),
            measurements_summary=list(
                getattr(specification, "measurements", [])
            ),
            design_concept_summary=[
                *getattr(specification, "style_preferences", []),
                *getattr(specification, "design_concept", []),
            ],
            space_planning_summary=list(
                getattr(specification, "space_planning", [])
            ),
            furniture_summary=list(
                getattr(specification, "furniture_requirements", [])
            ),
            materials_finishes_summary=list(
                getattr(specification, "materials_finishes", [])
            ),
            lighting_summary=list(
                getattr(specification, "lighting_design", [])
            ),
            color_palette_summary=list(
                getattr(specification, "color_palette", [])
            ),
            architectural_elements_summary=list(
                getattr(specification, "architectural_elements", [])
            ),
            mood_board_summary=[
                *getattr(specification, "mood_board", []),
                "Document the project-specific visual atmosphere and design direction.",
                "Document style, color, material, furniture, lighting, and architectural/detail references.",
                "Document visual elements to avoid where they would create generic or template-driven results.",
            ],
            visual_outputs_summary=list(
                getattr(specification, "visual_outputs", [])
            ),
            platform_handoff_summary=list(
                getattr(specification, "platform_requirements", [])
            ),
            originality_summary=list(
                getattr(specification, "originality_requirements", [])
            ),
            qa_summary=[
                *getattr(qa_plan, "requirement_checks", []),
                *getattr(qa_plan, "spatial_checks", []),
                *getattr(qa_plan, "design_checks", []),
                *getattr(qa_plan, "technical_checks", []),
                *getattr(qa_plan, "visualization_checks", []),
                *getattr(qa_plan, "mood_board_checks", []),
                *getattr(qa_plan, "originality_checks", []),
                *getattr(qa_plan, "handoff_checks", []),
                *getattr(qa_plan, "acceptance_criteria", []),
            ],
            review_summary=list(
                getattr(specification, "review_requirements", [])
            ),
            delivery_summary=list(
                getattr(specification, "delivery_requirements", [])
            ),
            assumptions=list(
                getattr(qa_plan, "risks", [])
            ),
        )

        self._apply_intents(package, intents)

        return package

    @staticmethod
    def _apply_intents(
        package: InteriorDesignDocumentationPackage,
        intents: set[str],
    ) -> None:
        if "full_interior_design" in intents:
            package.intent_outputs["full_interior_design"] = [
                "Complete Interior Design documentation package",
                "Integrated spatial, furniture, materials, lighting, color, architectural, and visual direction",
                "Mood board and project-specific design direction",
                "Professional-tool handoff documentation",
            ]

        if "room_design" in intents:
            package.intent_outputs["room_design"] = [
                "Room-specific design documentation",
                "Room layout and functional requirements",
                "Furniture, materials, lighting, and atmosphere direction",
                "Room-specific mood board documentation",
            ]

        if "living_room" in intents:
            package.intent_outputs["living_room"] = [
                "Living-room layout and furniture composition",
                "Materials, color, lighting, and atmosphere direction",
                "Living-room mood board documentation",
            ]

        if "bedroom" in intents:
            package.intent_outputs["bedroom"] = [
                "Bedroom layout, storage, privacy, and furniture direction",
                "Materials, textiles, color, and bedside lighting direction",
                "Bedroom mood board documentation",
            ]

        if "kitchen" in intents:
            package.intent_outputs["kitchen"] = [
                "Kitchen work-zone and circulation documentation",
                "Cabinetry, appliances, work surfaces, materials, finishes, and lighting direction",
                "Kitchen mood board documentation",
            ]

        if "bathroom" in intents:
            package.intent_outputs["bathroom"] = [
                "Bathroom fixture and circulation documentation",
                "Wet-area materials, finishes, storage, color, and lighting direction",
                "Bathroom mood board documentation",
            ]

        if "office_commercial" in intents:
            package.intent_outputs["office_commercial"] = [
                "Workspace or commercial-space zoning documentation",
                "Furniture, functionality, brand atmosphere, materials, and lighting direction",
                "Workspace mood board documentation",
            ]

        if "space_planning" in intents:
            package.intent_outputs["space_planning"] = [
                "Spatial zoning and circulation documentation",
                "Furniture relationships and functional-area planning",
                "Mood board supporting the spatial concept and visual direction",
            ]

        if "redesign" in intents:
            package.intent_outputs["redesign"] = [
                "Existing-condition and retained-element documentation",
                "Proposed redesign changes and visual direction",
                "Redesign mood board showing retained and proposed elements",
            ]

        if "interior_styling" in intents:
            package.intent_outputs["interior_styling"] = [
                "Interior styling direction",
                "Furniture accents, textiles, decorative elements, materials, colors, and lighting",
                "Styling mood board documentation",
            ]

        if "furniture_selection" in intents:
            package.intent_outputs["furniture_selection"] = [
                "Furniture selection and placement documentation",
                "Sizing, proportion, function, material, color, and budget considerations",
                "Furniture-focused mood board documentation",
            ]

        if "materials_finishes" in intents:
            package.intent_outputs["materials_finishes"] = [
                "Material and finish palette documentation",
                "Surface, texture, color, pattern, durability, and technical considerations",
                "Materials and finishes mood board documentation",
            ]

        if "lighting_design" in intents:
            package.intent_outputs["lighting_design"] = [
                "Natural, ambient, task, accent, and atmospheric lighting documentation",
                "Fixture, light-quality, color-temperature, contrast, and technical direction",
                "Lighting-focused mood board documentation",
            ]

        if "general_interior_design" in intents or not intents:
            package.intent_outputs["general_interior_design"] = [
                "Project-specific Interior Design documentation",
                "Spatial, furniture, materials, finishes, lighting, color, and architectural summary",
                "Mood board and visual-direction documentation",
                "Professional-tool handoff documentation",
            ]
