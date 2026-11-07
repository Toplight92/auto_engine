from app.agents.classifier import ClassifierAgent
from app.agents.interior_delivery import InteriorDesignDeliveryAgent
from app.agents.interior_documentation import InteriorDesignDocumentationAgent
from app.agents.interior_qa import InteriorDesignQAAgent
from app.agents.interior_specification import InteriorDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


def build_delivery(text):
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

    documentation = InteriorDesignDocumentationAgent().generate(
        request=request,
        classification=classification,
        specification=specification,
        qa_plan=qa_plan,
    )

    package = InteriorDesignDeliveryAgent().prepare(
        request=request,
        project_id="interior-test-001",
        classification=classification,
        specification=specification,
        qa_plan=qa_plan,
        documentation=documentation,
    )

    return classification, specification, qa_plan, documentation, package


def test_full_interior_delivery():
    classification, specification, qa_plan, documentation, package = (
        build_delivery("Create a complete interior design")
    )

    assert "interior_design" in classification.categories
    assert "full_interior_design" in classification.design_intents
    assert package.project_id == "interior-test-001"
    assert package.status == "ready_for_interior_handoff"
    assert package.completed_artifacts
    assert package.design_handoff_items
    assert package.visualization_requirements
    assert package.professional_tool_requirements
    assert package.review_items
    assert package.risks


def test_living_room_delivery():
    classification, _, _, _, package = build_delivery(
        "Design my living room"
    )

    assert "living_room" in classification.design_intents
    assert package.intent_outputs["living_room"]
    assert any(
        "mood board" in item.lower()
        for item in package.intent_outputs["living_room"]
    )


def test_redesign_delivery():
    classification, _, _, _, package = build_delivery(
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


def test_external_platform_boundary():
    _, _, _, _, package = build_delivery(
        "Create a complete interior design"
    )

    assert any(
        "external execution surfaces" in item.lower()
        for item in package.professional_tool_requirements
    )
    assert any(
        "do not claim external" in item.lower()
        for item in package.professional_tool_requirements
    )


def test_mood_board_delivery_boundary():
    _, _, _, _, package = build_delivery(
        "Create a complete interior design"
    )

    assert any(
        "mood board" in item.lower()
        for item in package.design_handoff_items
    )
    assert any(
        "project-specific" in item.lower()
        and "template" in item.lower()
        for item in package.risks
    )
