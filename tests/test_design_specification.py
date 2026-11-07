"""Tests for the specialized UI/UX design specification layer."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class UIDesignSpecificationTests(unittest.TestCase):

    def _build(self, text, intents):
        request = ClientRequest(
            raw_request=text,
            client_name="Test Client",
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

        return UIDesignSpecificationAgent().generate(
            request,
            classification,
            assessment,
            {},
        )

    def test_mobile_app_specification_is_project_specific(self):
        specification = self._build(
            "Design the UI/UX for a mobile banking app.",
            ["mobile_app"],
        )

        self.assertIn(
            "mobile_app",
            specification.intent_outputs,
        )
        self.assertTrue(specification.screens)
        self.assertTrue(specification.responsive_behavior)
        self.assertTrue(specification.originality_requirements)

    def test_prototype_specification_contains_prototype_outputs(self):
        specification = self._build(
            "Create a high-fidelity prototype for a mobile app.",
            ["mobile_app", "prototype"],
        )

        self.assertIn(
            "prototype",
            specification.intent_outputs,
        )
        self.assertTrue(specification.prototype_flows)

    def test_dashboard_specification_is_not_automation(self):
        specification = self._build(
            "Design a dashboard interface for a sales analytics product.",
            ["dashboard"],
        )

        self.assertIn(
            "dashboard",
            specification.intent_outputs,
        )
        self.assertTrue(specification.components)
        self.assertNotIn(
            "trigger",
            " ".join(specification.acceptance_criteria).lower(),
        )

    def test_design_system_specification_contains_components(self):
        specification = self._build(
            "Create a design system for a financial web application.",
            ["web_app", "design_system"],
        )

        self.assertIn(
            "design_system",
            specification.intent_outputs,
        )
        self.assertTrue(specification.design_system)

    def test_redesign_specification_preserves_project_context(self):
        specification = self._build(
            "Redesign the customer portal UX.",
            ["redesign"],
        )

        self.assertEqual(
            specification.project_context,
            "Redesign the customer portal UX.",
        )
        self.assertIn(
            "redesign",
            specification.intent_outputs,
        )


if __name__ == "__main__":
    unittest.main()
