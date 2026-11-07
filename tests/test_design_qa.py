"""Tests for the specialized UI/UX design QA layer."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.design_qa import UIDesignQAAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class UIDesignQATests(unittest.TestCase):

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

        return UIDesignQAAgent().create_qa_plan(
            request,
            classification,
            assessment,
            specification,
        )

    def test_mobile_app_qa_contains_mobile_checks(self):
        plan = self._build(
            "Design the UI/UX for a mobile banking app.",
            ["mobile_app"],
        )

        self.assertTrue(plan.checks)
        self.assertTrue(plan.requirement_checks)
        self.assertTrue(plan.accessibility_checks)
        self.assertTrue(plan.originality_checks)

        self.assertIn(
            "mobile_app",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "touch" in item.lower()
                for item in plan.intent_checks["mobile_app"]
            )
        )

    def test_dashboard_qa_contains_dashboard_checks(self):
        plan = self._build(
            "Design a dashboard interface for a sales analytics product.",
            ["dashboard"],
        )

        self.assertIn(
            "dashboard",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "hierarchy" in item.lower()
                for item in plan.intent_checks["dashboard"]
            )
        )

        self.assertTrue(plan.consistency_checks)

    def test_prototype_qa_contains_interaction_checks(self):
        plan = self._build(
            "Create a high-fidelity prototype for a mobile app.",
            ["mobile_app", "prototype"],
        )

        self.assertIn(
            "prototype",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "interaction" in item.lower()
                or "transition" in item.lower()
                for item in plan.intent_checks["prototype"]
            )
        )

    def test_redesign_qa_contains_existing_experience_checks(self):
        plan = self._build(
            "Redesign the customer portal UX.",
            ["redesign"],
        )

        self.assertIn(
            "redesign",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "existing" in item.lower()
                for item in plan.intent_checks["redesign"]
            )
        )

        self.assertTrue(
            any(
                "preserved" in item.lower()
                for item in plan.intent_checks["redesign"]
            )
        )

    def test_design_system_qa_contains_component_checks(self):
        plan = self._build(
            "Create a design system for a financial web application.",
            ["web_app", "design_system"],
        )

        self.assertIn(
            "design_system",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "component" in item.lower()
                for item in plan.intent_checks["design_system"]
            )
        )

    def test_ux_research_qa_contains_evidence_checks(self):
        plan = self._build(
            "Conduct UX research for a mobile finance application.",
            ["mobile_app", "ux_research"],
        )

        self.assertIn(
            "ux_research",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "evidence" in item.lower()
                or "assumption" in item.lower()
                for item in plan.intent_checks["ux_research"]
            )
        )

    def test_usability_qa_contains_friction_checks(self):
        plan = self._build(
            "Perform a usability audit of the customer portal.",
            ["usability"],
        )

        self.assertIn(
            "usability",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "friction" in item.lower()
                for item in plan.intent_checks["usability"]
            )
        )

    def test_wireframe_qa_contains_structure_check(self):
        plan = self._build(
            "Create wireframes for a customer service application.",
            ["wireframe"],
        )

        self.assertIn(
            "wireframe",
            plan.intent_checks,
        )

        self.assertTrue(
            any(
                "structure" in item.lower()
                or "hierarchy" in item.lower()
                for item in plan.intent_checks["wireframe"]
            )
        )


if __name__ == "__main__":
    unittest.main()
