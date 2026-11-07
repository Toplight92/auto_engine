"""Tests for the specialized UI/UX design delivery layer."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.design_delivery import UIDesignDeliveryAgent
from app.agents.design_documentation import UIDesignDocumentationAgent
from app.agents.design_qa import UIDesignQAAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class UIDesignDeliveryTests(unittest.TestCase):
    def _build(self, text, intents):
        request = ClientRequest(
            raw_request=text,
            client_name="Design Delivery Test Client",
        )

        classifier = ClassifierAgent()
        classification = classifier.classify(request)

        requirements_agent = RequirementsAgent()
        assessment = requirements_agent.analyze(request)
        assessment = requirements_agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
            intents,
        )

        specification = UIDesignSpecificationAgent().generate(
            request,
            classification,
            assessment,
            {},
        )

        qa_plan = UIDesignQAAgent().create_qa_plan(
            request=request,
            classification=classification,
            assessment=assessment,
            specification=specification,
        )

        documentation = UIDesignDocumentationAgent().generate(
            request=request,
            classification=classification,
            specification=specification,
            qa_plan=qa_plan,
        )

        return UIDesignDeliveryAgent().prepare(
            request=request,
            project_id="design-delivery-test-project",
            classification=classification,
            specification=specification,
            qa_plan=qa_plan,
            documentation=documentation,
        )

    def test_mobile_app_delivery_is_design_specific(self):
        package = self._build(
            "Design the UI/UX for a mobile banking app.",
            ["mobile_app"],
        )

        self.assertEqual(
            package.status,
            "ready_for_design_handoff",
        )
        self.assertIn(
            "design_specification",
            package.completed_artifacts,
        )
        self.assertIn(
            "design_qa",
            package.completed_artifacts,
        )
        self.assertIn(
            "design_documentation",
            package.completed_artifacts,
        )

    def test_design_delivery_does_not_contain_production_fields(self):
        package = self._build(
            "Redesign the customer portal UX.",
            ["redesign"],
        )

        self.assertFalse(
            hasattr(package, "production_ready")
        )
        self.assertFalse(
            hasattr(package, "deployment_readiness")
        )
        self.assertFalse(
            hasattr(package, "deployment_requirements")
        )

    def test_intent_outputs_survive_delivery(self):
        package = self._build(
            "Create a high-fidelity prototype for a mobile app.",
            ["mobile_app", "prototype"],
        )

        self.assertIn("mobile_app", package.intent_outputs)
        self.assertIn("prototype", package.intent_outputs)


if __name__ == "__main__":
    unittest.main()
