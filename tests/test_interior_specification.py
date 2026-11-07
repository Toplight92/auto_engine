from app.agents.interior_specification import InteriorDesignSpecificationAgent
from app.core.models import ClientRequest
from app.agents.classifier import ClassifierAgent
from app.agents.requirements import RequirementsAgent


def build_specification(text):
    request = ClientRequest(raw_request=text)
    classification = ClassifierAgent().classify(request)

    requirements_agent = RequirementsAgent()
    assessment = requirements_agent.analyze(request)
    assessment = requirements_agent.enrich_for_classification(
        assessment,
        classification.categories,
        classification.design_intents,
    )

    architecture = None

    return (
        classification,
        InteriorDesignSpecificationAgent().generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        ),
    )


def test_living_room_specification():
    classification, specification = build_specification(
        "Design my living room"
    )

    assert "interior_design" in classification.categories
    assert "living_room" in classification.design_intents
    assert specification.project_context == "Design my living room"
    assert specification.space_scope
    assert specification.space_planning
    assert specification.furniture_requirements
    assert specification.intent_outputs["living_room"]


def test_space_planning_specification():
    classification, specification = build_specification(
        "Plan the layout of a new office"
    )

    assert "interior_design" in classification.categories
    assert "space_planning" in classification.design_intents
    assert specification.space_planning
    assert specification.furniture_requirements
    assert specification.intent_outputs["space_planning"]


def test_materials_finishes_specification():
    classification, specification = build_specification(
        "Select furniture and finishes for my home"
    )

    assert "interior_design" in classification.categories
    assert "furniture_selection" in classification.design_intents
    assert "materials_finishes" in classification.design_intents
    assert specification.furniture_requirements
    assert specification.materials_finishes
    assert specification.intent_outputs["furniture_selection"]
    assert specification.intent_outputs["materials_finishes"]


def test_full_interior_design_specification():
    classification, specification = build_specification(
        "Create a complete interior design"
    )

    assert "interior_design" in classification.categories
    assert "full_interior_design" in classification.design_intents
    assert specification.design_concept
    assert specification.space_planning
    assert specification.visual_outputs
    assert specification.originality_requirements
    assert specification.acceptance_criteria
    assert specification.intent_outputs["full_interior_design"]


def test_project_specific_originality_requirements():
    _, specification = build_specification(
        "Redesign my house interior"
    )

    assert specification.originality_requirements
    assert any(
        "project" in item.lower()
        for item in specification.originality_requirements
    )
    assert any(
        "generic" in item.lower()
        or "template" in item.lower()
        for item in specification.originality_requirements
    )
