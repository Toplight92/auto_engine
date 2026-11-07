"""Regression tests for Digital Marketing QA planning."""

import unittest

from app.agents.architect import ArchitectAgent
from app.agents.classifier import ClassifierAgent
from app.agents.marketing_qa import MarketingQAAgent
from app.agents.marketing_specification import MarketingSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class MarketingQATests(unittest.TestCase):

    def setUp(self):
        self.classifier = ClassifierAgent()
        self.requirements = RequirementsAgent()
        self.architect = ArchitectAgent()
        self.specification_agent = MarketingSpecificationAgent()
        self.qa_agent = MarketingQAAgent()

    def build_qa(self, raw_request):
        request = ClientRequest(raw_request=raw_request)

        classification = self.classifier.classify(request)

        assessment = self.requirements.analyze(request)
        assessment = self.requirements.enrich_for_classification(
            assessment,
            classification.categories,
            classification.design_intents,
        )

        architecture = self.architect.design(
            request,
            classification,
            assessment,
        )

        specification = self.specification_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        )

        qa_plan = self.qa_agent.create_qa_plan(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
            specification=specification,
        )

        return classification, qa_plan

    def test_strategy_qa_contains_core_checks(self):
        classification, qa_plan = self.build_qa(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("strategy", classification.design_intents)

        check_ids = {check.check_id for check in qa_plan.checks}

        self.assertIn("MKT-001", check_ids)
        self.assertIn("MKT-002", check_ids)
        self.assertIn("MKT-003", check_ids)
        self.assertIn("MKT-004", check_ids)
        self.assertIn("MKT-007", check_ids)
        self.assertIn("MKT-009", check_ids)

        self.assertIn("strategy", qa_plan.intent_checks)
        self.assertTrue(qa_plan.acceptance_criteria)
        self.assertTrue(qa_plan.revision_requirements)

    def test_paid_advertising_qa_is_intent_specific(self):
        classification, qa_plan = self.build_qa(
            "Create a paid advertising campaign for an ecommerce store."
        )

        self.assertIn("paid_advertising", classification.design_intents)
        self.assertIn(
            "paid_advertising",
            qa_plan.intent_checks,
        )

        combined = " ".join(
            qa_plan.intent_checks["paid_advertising"]
        ).lower()

        self.assertIn("campaign", combined)
        self.assertIn("budget", combined)
        self.assertIn("tracking", combined)

    def test_lead_generation_qa_contains_capture_and_nurture(self):
        classification, qa_plan = self.build_qa(
            "Create a lead generation campaign for a real estate company."
        )

        self.assertIn("lead_generation", classification.design_intents)
        self.assertIn(
            "lead_generation",
            qa_plan.intent_checks,
        )

        combined = " ".join(
            qa_plan.intent_checks["lead_generation"]
        ).lower()

        self.assertIn("lead", combined)
        self.assertIn("capture", combined)
        self.assertIn("nurture", combined)

    def test_conversion_and_analytics_qa_combine(self):
        classification, qa_plan = self.build_qa(
            "Analyze our marketing campaign performance and optimize conversion rate."
        )

        self.assertIn(
            "conversion_optimization",
            classification.design_intents,
        )
        self.assertIn(
            "marketing_analytics",
            classification.design_intents,
        )

        self.assertIn(
            "conversion_optimization",
            qa_plan.intent_checks,
        )
        self.assertIn(
            "marketing_analytics",
            qa_plan.intent_checks,
        )

        self.assertTrue(
            qa_plan.intent_checks["conversion_optimization"]
        )
        self.assertTrue(
            qa_plan.intent_checks["marketing_analytics"]
        )

    def test_qa_requires_project_specificity(self):
        _, qa_plan = self.build_qa(
            "Create a digital marketing strategy for a fintech product."
        )

        combined = " ".join(
            [
                check.description
                for check in qa_plan.checks
            ]
            + qa_plan.acceptance_criteria
        ).lower()

        self.assertIn("project-specific", combined)
        self.assertIn("generic", combined)

    def test_paid_advertising_qa_remains_platform_agnostic(self):
        _, qa_plan = self.build_qa(
            "Create a paid advertising campaign for an ecommerce store."
        )

        combined = " ".join(
            qa_plan.intent_checks["paid_advertising"]
        ).lower()

        self.assertNotIn("meta ads", combined)
        self.assertNotIn("facebook ads", combined)
        self.assertNotIn("google ads", combined)
        self.assertNotIn("tiktok ads", combined)


if __name__ == "__main__":
    unittest.main()
