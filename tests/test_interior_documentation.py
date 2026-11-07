from app.agents.classifier import ClassifierAgent
from app.agents.interior_documentation import InteriorDesignDocumentationAgent
from app.agents.interior_qa import InteriorDesignQAAgent
from app.agents.interior_specification import InteriorDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


def build_documentation(text):
    request = ClientRequest(raw_request=text)

    classifier = ClassifierAgent()
    classification = classifier.classify(request)

    requirements_agent = RequirementsAgent()
    assessment = requirements_agent.analyze(request)
    assessment = requirements_agent.enrich_for_classification(
        assessment,
        classification.categories,
        classification.design_intents,
    )

    specification = InteriorDesignSpecificationAgent().generate(
        request=request,
        classification=classification,
        assessment=assessment,
        architecture=None,
    )

    qa_plan = InteriorDesignQAAgent().create_qa_plan(
        request=request,
        classification=classification,
        assessment=assessment,
        specification=specification,
    )

    package = InteriorDesignDocumentationAgent().generate(
        request=request,
        classification=classification,
        specification=specification,
        qa_plan=qa_plan,
    )

    return classification, specification, qa_plan, package


def test_full_interior_documentation():
    classification, specification, qa_plan, package = build_documentation(
        "Create a complete interior design"
    )

    assert "interior_design" in classification.categories
    assert "full_interior_design" in classification.design_intents
    assert package.project_context == "Create a complete interior design"
    assert package.project_summary
    assert package.qa_summary
    assert package.mood_board_summary
    assert package.platform_handoff_summary


def test_living_room_documentation():
    classification, _, _, package = build_documentation(
        "Design my living room"
    )

    assert "living_room" in classification.design_intents
    assert package.intent_outputs["living_room"]
    assert any(
        "mood board" in item.lower()
        for item in package.intent_outputs["living_room"]
    )


def test_redesign_documentation():
    classification, _, _, package = build_documentation(
        "Redesign my house interior"
    )

    assert "redesign" in classification.design_intents
    assert package.intent_outputs["redesign"]
    assert any(
        "retained" in item.lower()
        for item in package.intent_outputs["redesign"]
    )
    assert any(
        "mood board" in item.lower()
        for item in package.intent_outputs["redesign"]
    )


def test_materials_and_lighting_documentation():
    classification, _, _, package = build_documentation(
        "Select furniture and finishes for my home"
    )

    assert "interior_design" in classification.categories
    assert "materials_finishes" in classification.design_intents
    assert package.materials_finishes_summary is not None
    assert package.intent_outputs["materials_finishes"]

    lighting_classification, _, _, lighting_package = build_documentation(
        "Create a room lighting plan"
    )

    assert "interior_design" in lighting_classification.categories
    assert "lighting_design" in lighting_classification.design_intents
    assert lighting_package.lighting_summary is not None
    assert lighting_package.intent_outputs["lighting_design"]
