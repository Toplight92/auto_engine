from app.agents.interior_qa import InteriorDesignQAAgent
from app.agents.interior_specification import InteriorDesignSpecificationAgent
from app.agents.classifier import ClassifierAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


def build_qa(text):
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

    return classification, specification, qa_plan


def test_living_room_qa():
    classification, specification, qa_plan = build_qa(
        "Design my living room"
    )

    assert "interior_design" in classification.categories
    assert "living_room" in classification.design_intents
    assert specification.project_context == "Design my living room"
    assert len(qa_plan.checks) == 11
    assert qa_plan.intent_checks["living_room"]
    assert qa_plan.spatial_checks
    assert qa_plan.design_checks
    assert qa_plan.visualization_checks


def test_space_planning_qa():
    classification, specification, qa_plan = build_qa(
        "Plan the layout of a new office"
    )

    assert "space_planning" in classification.design_intents
    assert qa_plan.intent_checks["space_planning"]
    assert qa_plan.spatial_checks
    assert any(
        "measurement" in check.lower()
        for check in qa_plan.intent_checks["space_planning"]
    )


def test_kitchen_qa():
    classification, specification, qa_plan = build_qa(
        "Design my kitchen"
    )

    assert "kitchen" in classification.design_intents
    assert qa_plan.intent_checks["kitchen"]
    assert qa_plan.technical_checks
    assert any(
        "cabinet" in check.lower()
        or "appliance" in check.lower()
        for check in qa_plan.intent_checks["kitchen"]
    )


def test_materials_finishes_qa():
    classification, specification, qa_plan = build_qa(
        "Select furniture and finishes for my home"
    )

    assert "furniture_selection" in classification.design_intents
    assert "materials_finishes" in classification.design_intents
    assert qa_plan.intent_checks["furniture_selection"]
    assert qa_plan.intent_checks["materials_finishes"]


def test_professional_tool_handoff_boundary():
    _, _, qa_plan = build_qa(
        "Create a complete interior design"
    )

    assert qa_plan.handoff_checks
    assert any(
        "coohom" in check.lower()
        or "revit" in check.lower()
        for check in qa_plan.handoff_checks
    )
    assert any(
        "execution evidence" in check.lower()
        for check in qa_plan.handoff_checks
    )


def test_originality_and_project_fit():
    _, _, qa_plan = build_qa(
        "Redesign my house interior"
    )

    assert qa_plan.originality_checks
    assert any(
        "project" in check.lower()
        for check in qa_plan.originality_checks
    )
    assert any(
        "template" in check.lower()
        or "generic" in check.lower()
        for check in qa_plan.originality_checks
    )


def test_mood_board_qa_is_first_class():
    _, specification, qa_plan = build_qa(
        "Create a complete interior design"
    )

    assert isinstance(specification.mood_board, list)
    assert len(qa_plan.mood_board_checks) == 4
    assert any(
        "project-specific" in check.lower()
        for check in qa_plan.mood_board_checks
    )
    assert any(
        "generic" in check.lower() or "template" in check.lower()
        for check in qa_plan.mood_board_checks
    )


def test_intent_specific_mood_board_qa():
    cases = {
        "Design my living room": "living_room",
        "Plan the layout of a new office": "space_planning",
        "Redesign my house interior": "redesign",
        "Select furniture and finishes for my home": "furniture_selection",
        "Create a room lighting plan": "lighting_design",
    }

    for request_text, intent in cases.items():
        classification, _, qa_plan = build_qa(request_text)

        assert "interior_design" in classification.categories
        assert intent in classification.design_intents
        assert qa_plan.intent_checks[intent]
        assert any(
            "mood board" in check.lower()
            for check in qa_plan.intent_checks[intent]
        )
