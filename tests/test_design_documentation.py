"""Tests for the specialized UI/UX design documentation layer."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.design_documentation import UIDesignDocumentationAgent
from app.agents.design_qa import UIDesignQAAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class UIDesignDocumentationTests(unittest.TestCase):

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

        specification = UIDesignSpecificationAgent().generate(
            request,
            classification,
            assessment,
            {},
        )

        qa_plan = UIDesignQAAgent().create_qa_plan(
            request,
            classification,
            assessment,
            specification,
        )

        return UIDesignDocumentationAgent().generate(
            request,
            classification,
            specification,
            qa_plan,
        )

    def test_mobile_app_documentation_contains_screen_and_user_context(self):
        package = self._build(
            "Design the UI/UX for a mobile banking app.",
            ["mobile_app"],
        )

        self.assertEqual(
            package.project_context,
            "Design the UI/UX for a mobile banking app.",
        )
        self.assertTrue(package.user_summary)
        self.assertTrue(package.screen_summary)
        self.assertTrue(package.responsive_summary)
        self.assertTrue(package.accessibility_summary)

    def test_dashboard_documentation_contains_component_summary(self):
        package = self._build(
            "Design a dashboard interface for a sales analytics product.",
            ["dashboard"],
        )

        self.assertTrue(package.component_summary)
        self.assertIn(
            "dashboard",
            package.intent_outputs,
        )

        self.assertTrue(
            any(
                "hierarchy" in item.lower()
                for item in package.intent_outputs["dashboard"]
            )
        )

    def test_prototype_documentation_contains_prototype_summary(self):
        package = self._build(
            "Create a high-fidelity prototype for a mobile app.",
            ["mobile_app", "prototype"],
        )

        self.assertTrue(package.prototype_summary)
        self.assertIn(
            "prototype",
            package.intent_outputs,
        )

    def test_redesign_documentation_contains_existing_experience_outputs(self):
        package = self._build(
            "Redesign the customer portal UX.",
            ["redesign"],
        )

        self.assertIn(
            "redesign",
            package.intent_outputs,
        )

        self.assertTrue(
            any(
                "existing" in item.lower()
                for item in package.intent_outputs["redesign"]
            )
        )

    def test_design_system_documentation_contains_system_details(self):
        package = self._build(
            "Create a design system for a financial web application.",
            ["web_app", "design_system"],
        )

        self.assertTrue(package.design_system_summary)
        self.assertIn(
            "design_system",
            package.intent_outputs,
        )

        self.assertTrue(
            any(
                "component" in item.lower()
                for item in package.intent_outputs["design_system"]
            )
        )

    def test_documentation_preserves_project_specificity(self):
        package = self._build(
            "Design a distinctive customer onboarding experience.",
            ["general_ui_ux"],
        )

        self.assertTrue(package.originality_summary)

        self.assertTrue(
            any(
                "project" in item.lower()
                or "context" in item.lower()
                for item in package.originality_summary
            )
        )

        self.assertTrue(package.handoff_summary)
        self.assertTrue(package.qa_summary)


if __name__ == "__main__":
    unittest.main()
