"""Specialized Interior Design quality assurance for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class InteriorDesignQACheck:
    """One Interior Design quality check."""

    check_id: str
    name: str
    category: str
    objective: str
    expected_result: str
    priority: str = "medium"


@dataclass
class InteriorDesignQAPlan:
    """Structured quality-assurance plan for Interior Design."""

    checks: List[InteriorDesignQACheck] = field(default_factory=list)
    requirement_checks: List[str] = field(default_factory=list)
    spatial_checks: List[str] = field(default_factory=list)
    design_checks: List[str] = field(default_factory=list)
    technical_checks: List[str] = field(default_factory=list)
    originality_checks: List[str] = field(default_factory=list)
    visualization_checks: List[str] = field(default_factory=list)
    mood_board_checks: List[str] = field(default_factory=list)
    handoff_checks: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    intent_checks: Dict[str, List[str]] = field(default_factory=dict)


class InteriorDesignQAAgent:
    """Evaluate an Interior Design specification against project requirements."""

    name = "interior_design_qa"

    def create_qa_plan(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        specification: Any,
    ) -> InteriorDesignQAPlan:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        checks = [
            InteriorDesignQACheck(
                check_id="INT-001",
                name="Requirement coverage",
                category="requirements",
                objective="Verify that the interior specification addresses the project's stated requirements.",
                expected_result="Relevant spatial, functional, aesthetic, and delivery requirements are represented.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-002",
                name="Space and measurement coverage",
                category="spatial",
                objective="Verify that the available space information, dimensions, existing conditions, and spatial constraints are represented.",
                expected_result="Required measurements, room conditions, openings, adjacencies, and spatial constraints are identified where applicable.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-003",
                name="Functional planning",
                category="spatial",
                objective="Verify that the proposed planning supports the intended activities, circulation, storage, privacy, and practical use of the space.",
                expected_result="Functional zones, circulation, furniture placement, and practical requirements are appropriately addressed.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-004",
                name="Design coherence",
                category="design",
                objective="Verify that the concept, style, furniture, materials, finishes, lighting, and colors form a coherent project-specific direction.",
                expected_result="Major design elements support a consistent and deliberate interior concept.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-005",
                name="Furniture and material coordination",
                category="design",
                objective="Verify that furniture, fixtures, materials, finishes, textures, and colors are coordinated with the space and intended use.",
                expected_result="Selections are spatially appropriate, functionally suitable, and visually coordinated.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-006",
                name="Lighting coverage",
                category="design",
                objective="Verify that natural and artificial lighting requirements are considered where relevant.",
                expected_result="Ambient, task, accent, atmospheric, and technical lighting requirements are addressed where applicable.",
                priority="medium",
            ),
            InteriorDesignQACheck(
                check_id="INT-007",
                name="Technical and constraint coverage",
                category="technical",
                objective="Verify that budget, building, structural, electrical, plumbing, HVAC, safety, accessibility, and other applicable constraints are represented.",
                expected_result="Relevant technical and project constraints are identified before execution.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-008",
                name="Visualization readiness",
                category="visualization",
                objective="Verify that required visual outputs are sufficiently specified for downstream visualization or rendering.",
                expected_result="Required plans, mood boards, 3D views, renders, walkthroughs, or other visual outputs are clearly defined.",
                priority="medium",
            ),
            InteriorDesignQACheck(
                check_id="INT-009",
                name="Project-specific design",
                category="originality",
                objective="Verify that interior decisions are derived from the project's own space, users, purpose, and constraints.",
                expected_result="The specification contains deliberate project-specific direction rather than unexplained generic design reuse.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-010",
                name="Professional-tool handoff",
                category="handoff",
                objective="Verify that the specification contains sufficient information for authorized professional interior-design, BIM, CAD, or visualization execution.",
                expected_result="Relevant information can be handed to platforms such as Coohom, Revit, AutoCAD, or other authorized tools without claiming that external execution has already occurred.",
                priority="high",
            ),
            InteriorDesignQACheck(
                check_id="INT-011",
                name="Review and revision readiness",
                category="handoff",
                objective="Verify that review criteria, approval points, unresolved items, and revision requirements are defined.",
                expected_result="The design can be reviewed, revised, and approved using explicit project criteria.",
                priority="medium",
            ),
        ]

        plan = InteriorDesignQAPlan(
            checks=checks,
            requirement_checks=[
                "Verify the required rooms, spaces, measurements, users, and functional requirements are represented.",
                "Verify existing conditions and project constraints are captured where applicable.",
                "Verify required visual outputs and delivery requirements are represented.",
            ],
            spatial_checks=[
                "Verify functional zoning and circulation are appropriate to the intended use.",
                "Verify furniture placement is compatible with available space and movement.",
                "Verify spatial decisions are traceable to measurements and existing conditions.",
            ],
            design_checks=[
                "Verify the design concept is coherent across furniture, materials, finishes, lighting, and color.",
                "Verify selections support the intended atmosphere, function, durability, and user needs.",
                "Verify architectural elements are coordinated with the overall interior direction where applicable.",
            ],
            technical_checks=[
                "Verify relevant structural, electrical, plumbing, HVAC, fire-safety, accessibility, and building constraints are identified.",
                "Verify budget, sourcing, availability, durability, and procurement constraints are addressed where applicable.",
                "Verify technical assumptions are distinguished from confirmed project information.",
            ],
            originality_checks=[
                "Verify design decisions are specific to the project's space, users, lifestyle, purpose, and identity.",
                "Verify unrelated room templates, repeated furniture schemes, or generic design patterns are not reused without contextual justification.",
            ],
            visualization_checks=[
                "Verify required visualization views and outputs are explicitly defined.",
                "Verify visualization requirements contain sufficient spatial, material, lighting, and camera/context information where applicable.",
            ],
            mood_board_checks=[
                "Verify the mood board establishes a project-specific visual atmosphere and design direction.",
                "Verify style, color, material, furniture, lighting, and architectural/detail references are appropriate to the project.",
                "Verify the mood board supports the identified Interior Design intent rather than using a generic collage.",
                "Verify visual elements to avoid are identified where they would create generic or template-driven results.",
            ],
            handoff_checks=[
                "Verify the specification can be transferred into an authorized professional design workflow.",
                "Verify Coohom, Revit, AutoCAD, 3D, or other platform requirements are identified only where applicable.",
                "Verify the documentation does not claim that an external platform has executed work unless execution evidence exists.",
            ],
            acceptance_criteria=[
                "Required spaces, dimensions, users, and functional requirements are represented.",
                "Spatial planning supports the intended activities and circulation.",
                "Concept, furniture, materials, finishes, lighting, and color direction are coherent.",
                "Relevant technical, budget, safety, accessibility, and sustainability constraints are addressed.",
                "Required visualization and professional-tool handoff information is defined.",
                "Design decisions are specific to the project rather than generic template reuse.",
                "The specification is sufficiently complete for review, revision, visualization, and professional execution handoff.",
            ],
            risks=[
                "Incomplete or inaccurate measurements may produce unsuitable spatial decisions.",
                "Unverified existing conditions may affect furniture, architectural, electrical, plumbing, or technical planning.",
                "Material and furniture availability may require later substitutions.",
                "External platform capabilities and authorized integrations may vary by project and must be verified before execution.",
            ],
        )

        self._apply_intents(plan, intents)

        return plan

    @staticmethod
    def _apply_intents(
        plan: InteriorDesignQAPlan,
        intents: set[str],
    ) -> None:
        if "full_interior_design" in intents:
            plan.intent_checks["full_interior_design"] = [
                "Verify all major interior-design domains are covered.",
                "Verify the complete concept can proceed to visualization and professional-tool handoff.",
                "Verify the mood board unifies the project's space planning, furniture, materials, finishes, lighting, color, and architectural direction.",
            ]

        if "room_design" in intents:
            plan.intent_checks["room_design"] = [
                "Verify the selected room has complete spatial and functional coverage.",
                "Verify furniture, materials, lighting, and visual outputs are appropriate to the room.",
                "Verify the mood board establishes a room-specific atmosphere, style, color, materials, furniture, and lighting direction.",
            ]

        if "living_room" in intents:
            plan.intent_checks["living_room"] = [
                "Verify seating, circulation, focal points, storage, lighting, and atmosphere are addressed.",
                "Verify the mood board reflects the living-room atmosphere, furniture composition, materials, color, and lighting direction.",
            ]

        if "bedroom" in intents:
            plan.intent_checks["bedroom"] = [
                "Verify sleeping, storage, privacy, circulation, lighting, and atmosphere requirements are addressed.",
                "Verify the mood board reflects rest, privacy, textiles, storage, materials, color, and bedside lighting direction.",
            ]

        if "kitchen" in intents:
            plan.intent_checks["kitchen"] = [
                "Verify work zones, circulation, cabinetry, appliances, materials, lighting, and technical coordination are addressed.",
                "Verify the mood board reflects cabinetry, work surfaces, appliances, materials, finishes, color, and task-lighting direction.",
            ]

        if "bathroom" in intents:
            plan.intent_checks["bathroom"] = [
                "Verify fixture layout, circulation, storage, wet-area materials, lighting, and technical coordination are addressed.",
                "Verify the mood board reflects fixtures, surfaces, wet-area materials, finishes, color, storage, and bathroom lighting direction.",
            ]

        if "office_commercial" in intents:
            plan.intent_checks["office_commercial"] = [
                "Verify user/activity zoning, circulation, furniture, functionality, brand context, and commercial requirements are addressed.",
                "Verify the mood board reflects workspace identity, productivity, furniture, materials, lighting, and brand atmosphere.",
            ]

        if "space_planning" in intents:
            plan.intent_checks["space_planning"] = [
                "Verify spatial zoning, circulation, furniture placement, and functional relationships are resolved.",
                "Verify layout decisions are supported by available measurements and existing conditions.",
                "Verify the mood board supports the spatial concept through furniture forms, materials, colors, lighting, atmosphere, and visual references.",
            ]

        if "redesign" in intents:
            plan.intent_checks["redesign"] = [
                "Verify existing conditions and retained elements are explicitly considered.",
                "Verify documented problems are addressed by the proposed redesign.",
                "Verify required existing functionality is preserved where specified.",
                "Verify the mood board communicates the proposed visual direction, retained elements, new materials, colors, furniture, lighting, and key changes.",
            ]

        if "interior_styling" in intents:
            plan.intent_checks["interior_styling"] = [
                "Verify style, furniture, decorative elements, materials, colors, and atmosphere form a coherent direction.",
                "Verify the mood board establishes a project-specific styling direction covering atmosphere, furniture accents, textiles, materials, colors, lighting, and decorative references.",
            ]

        if "furniture_selection" in intents:
            plan.intent_checks["furniture_selection"] = [
                "Verify furniture sizing, placement, function, style, material, and budget considerations are addressed.",
                "Verify the mood board supports furniture selection through appropriate forms, proportions, materials, colors, upholstery, and project-specific visual references.",
            ]

        if "materials_finishes" in intents:
            plan.intent_checks["materials_finishes"] = [
                "Verify material and finish selections address appearance, function, durability, technical suitability, and budget where applicable.",
                "Verify the mood board communicates the intended material and finish palette through representative surfaces, textures, colors, patterns, and material relationships.",
            ]

        if "lighting_design" in intents:
            plan.intent_checks["lighting_design"] = [
                "Verify natural, ambient, task, accent, and atmospheric lighting requirements are addressed where applicable.",
                "Verify lighting decisions are compatible with technical constraints.",
                "Verify the mood board communicates the intended lighting atmosphere through fixture references, light quality, color temperature, contrast, shadows, and illumination examples.",
            ]

        if "general_interior_design" in intents or not intents:
            plan.intent_checks["general_interior_design"] = [
                "Verify that QA scope matches the project's actual Interior Design deliverables.",
                "Verify the mood board establishes a project-specific visual direction covering atmosphere, style, color, materials, furniture, lighting, architectural/detail references, and elements to avoid.",
            ]
