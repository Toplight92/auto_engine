"""Specialized Interior Design specification generation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class InteriorDesignSpecification:
    """Structured specification for an Interior Design project."""

    project_context: str
    space_scope: List[str] = field(default_factory=list)
    users_lifestyle: List[str] = field(default_factory=list)
    functional_requirements: List[str] = field(default_factory=list)
    existing_conditions: List[str] = field(default_factory=list)
    measurements: List[str] = field(default_factory=list)
    style_preferences: List[str] = field(default_factory=list)
    design_concept: List[str] = field(default_factory=list)
    space_planning: List[str] = field(default_factory=list)
    furniture_requirements: List[str] = field(default_factory=list)
    materials_finishes: List[str] = field(default_factory=list)
    lighting_design: List[str] = field(default_factory=list)
    color_palette: List[str] = field(default_factory=list)
    architectural_elements: List[str] = field(default_factory=list)
    budget_constraints: List[str] = field(default_factory=list)
    technical_constraints: List[str] = field(default_factory=list)
    sustainability_requirements: List[str] = field(default_factory=list)
    visual_outputs: List[str] = field(default_factory=list)
    mood_board: List[str] = field(default_factory=list)
    platform_requirements: List[str] = field(default_factory=list)
    originality_requirements: List[str] = field(default_factory=list)
    review_requirements: List[str] = field(default_factory=list)
    delivery_requirements: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)


class InteriorDesignSpecificationAgent:
    """Build a project-specific Interior Design specification."""

    name = "interior_design_specification"

    def generate(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
    ) -> InteriorDesignSpecification:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        requirements = getattr(
            assessment,
            "domain_requirements",
            {},
        ).get(
            "interior_design",
            [],
        )

        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        specification = InteriorDesignSpecification(
            project_context=project_context,
            space_scope=self._requirements(
                requirements,
                "space",
            ),
            users_lifestyle=self._requirements(
                requirements,
                "users",
            ),
            functional_requirements=self._requirements(
                requirements,
                "functional",
            ),
            existing_conditions=self._requirements(
                requirements,
                "existing",
            ),
            measurements=self._requirements(
                requirements,
                "measurements",
            ),
            style_preferences=self._requirements(
                requirements,
                "style",
            ),
            design_concept=self._requirements(
                requirements,
                "concept",
            ),
            space_planning=self._requirements_any(
                requirements,
                "space planning",
                "arranged",
                "layout",
                "circulation",
                "furniture",
            ),
            furniture_requirements=self._requirements(
                requirements,
                "furniture",
            ),
            materials_finishes=self._requirements(
                requirements,
                "materials",
            ),
            lighting_design=self._requirements(
                requirements,
                "lighting",
            ),
            color_palette=self._requirements(
                requirements,
                "color",
            ),
            architectural_elements=self._requirements(
                requirements,
                "architectural",
            ),
            budget_constraints=self._requirements(
                requirements,
                "budget",
            ),
            technical_constraints=self._requirements(
                requirements,
                "technical",
            ),
            sustainability_requirements=self._requirements(
                requirements,
                "sustainability",
            ),
            visual_outputs=self._requirements(
                requirements,
                "visual",
            ),
            mood_board=self._requirements(
                requirements,
                "mood_board",
            ),
            platform_requirements=self._requirements(
                requirements,
                "platform",
            ),
            originality_requirements=[
                "Base interior-design decisions on this project's space, users, lifestyle, functional requirements, and design context.",
                "Do not reuse unrelated room layouts, furniture schemes, material palettes, or generic interior templates without contextual justification.",
                "Develop a deliberate design concept that connects spatial planning, furniture, materials, lighting, color, and architectural elements.",
                "Keep the proposed interior specific to the property, room, purpose, constraints, and client requirements.",
            ],
            review_requirements=self._requirements(
                requirements,
                "review",
            ),
            delivery_requirements=self._requirements(
                requirements,
                "delivery",
            ),
            acceptance_criteria=[
                "The required spaces, dimensions, existing conditions, and functional requirements are represented.",
                "The interior concept and style direction are appropriate to the project context.",
                "Space planning, furniture, materials, finishes, lighting, and color requirements are addressed where applicable.",
                "Relevant technical, budget, sustainability, and architectural constraints are identified.",
                "Required visual outputs and external platform requirements are clearly defined where applicable.",
                "Interior-design decisions are specific to the project rather than generic template reuse.",
                "The specification is complete enough for design development, visualization, review, and handoff.",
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
    def _requirements_any(
        requirements: List[str],
        *keywords: str,
    ) -> List[str]:
        lowered_keywords = tuple(
            keyword.lower()
            for keyword in keywords
        )

        return [
            requirement
            for requirement in requirements
            if any(
                keyword in requirement.lower()
                for keyword in lowered_keywords
            )
        ]

    @staticmethod
    def _apply_intents(
        specification: InteriorDesignSpecification,
        intents: set[str],
    ) -> None:
        specification.intent_outputs["mood_board"] = [
            "Project-specific visual atmosphere and design direction",
            "Style references appropriate to the identified interior-design intent",
            "Color, material, furniture, lighting, and architectural/detail references",
            "Visual elements to avoid where they would create generic or template-driven results",
        ]

        if "full_interior_design" in intents:
            specification.intent_outputs["full_interior_design"] = [
                "Complete interior concept",
                "Spatial planning",
                "Furniture and material direction",
                "Lighting and color direction",
                "Visualization requirements",
            ]

        if "room_design" in intents:
            specification.intent_outputs["room_design"] = [
                "Room-specific concept",
                "Room layout",
                "Furniture and finish direction",
                "Room visualization requirements",
            ]

        if "living_room" in intents:
            specification.intent_outputs["living_room"] = [
                "Living-room spatial arrangement",
                "Furniture composition",
                "Material and color direction",
                "Lighting and atmosphere",
                "Mood board focused on living-room atmosphere, furniture, materials, color, and lighting",
            ]

        if "bedroom" in intents:
            specification.intent_outputs["bedroom"] = [
                "Bedroom spatial arrangement",
                "Furniture and storage planning",
                "Material and color direction",
                "Lighting and atmosphere",
            ]

        if "kitchen" in intents:
            specification.intent_outputs["kitchen"] = [
                "Kitchen work-zone planning",
                "Cabinetry and appliance requirements",
                "Materials and finishes",
                "Lighting and technical coordination",
            ]

        if "bathroom" in intents:
            specification.intent_outputs["bathroom"] = [
                "Bathroom layout",
                "Fixture and storage requirements",
                "Materials and finishes",
                "Lighting and technical coordination",
            ]

        if "office_commercial" in intents:
            specification.intent_outputs["office_commercial"] = [
                "Workspace planning",
                "User and activity zoning",
                "Furniture and material direction",
                "Brand and atmosphere considerations",
            ]

        if "space_planning" in intents:
            specification.space_planning.extend([
                "Define circulation paths, functional zones, furniture placement, and spatial relationships.",
                "Resolve layout decisions against measurements, existing conditions, and practical use requirements.",
            ])
            specification.intent_outputs["space_planning"] = [
                "Spatial zoning",
                "Furniture placement",
                "Circulation planning",
                "Functional layout",
            ]

        if "redesign" in intents:
            specification.intent_outputs["redesign"] = [
                "Existing-space assessment",
                "Elements to retain",
                "Problems and constraints to resolve",
                "Required design changes",
                "Updated interior concept",
            ]

        if "interior_styling" in intents:
            specification.intent_outputs["interior_styling"] = [
                "Style direction",
                "Furniture and decorative elements",
                "Materials and finishes",
                "Color and atmosphere",
            ]

        if "furniture_selection" in intents:
            specification.intent_outputs["furniture_selection"] = [
                "Furniture requirements",
                "Furniture sizing and placement",
                "Style and material coordination",
                "Budget and sourcing considerations",
            ]

        if "materials_finishes" in intents:
            specification.intent_outputs["materials_finishes"] = [
                "Material palette",
                "Finish selections",
                "Color and texture relationships",
                "Technical and durability considerations",
            ]

        if "lighting_design" in intents:
            specification.intent_outputs["lighting_design"] = [
                "Natural-light considerations",
                "Ambient lighting",
                "Task lighting",
                "Accent and atmospheric lighting",
                "Lighting controls and technical requirements",
            ]

        if "general_interior_design" in intents or not intents:
            specification.intent_outputs["general_interior_design"] = [
                "Determine the appropriate Interior Design scope from the project context.",
                "Define the required spatial, material, furniture, lighting, visualization, and handoff outputs before production.",
            ]
