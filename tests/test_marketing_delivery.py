"""Regression tests for Digital Marketing delivery preparation."""

import unittest

from app.agents.architect import ArchitectAgent
from app.agents.classifier import ClassifierAgent
from app.agents.marketing_delivery import MarketingDeliveryAgent
from app.agents.marketing_documentation import MarketingDocumentationAgent
from app.agents.marketing_qa import MarketingQAAgent
from app.agents.marketing_specification import MarketingSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class MarketingDeliveryTests(unittest.TestCase):

    def setUp(self):
        self.classifier = ClassifierAgent()
        self.requirements = RequirementsAgent()
        self.architect = ArchitectAgent()
        self.specification_agent = MarketingSpecificationAgent()
        self.qa_agent = MarketingQAAgent()
        self.documentation_agent = MarketingDocumentationAgent()
        self.delivery_agent = MarketingDeliveryAgent()

    def build_delivery(self, raw_request):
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

        documentation = self.documentation_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
            specification=specification,
            qa_plan=qa_plan,
        )

        delivery = self.delivery_agent.prepare(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
            specification=specification,
            documentation=documentation,
            qa_plan=qa_plan,
        )

        return classification, delivery

    def test_strategy_delivery_is_ready_for_handoff(self):
        classification, delivery = self.build_delivery(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn(
            "digital_marketing",
            classification.categories,
        )
        self.assertEqual(
            delivery.status,
            "ready_for_marketing_handoff",
        )
        self.assertTrue(delivery.strategy_deliverables)
        self.assertTrue(delivery.audience_deliverables)
        self.assertTrue(delivery.measurement_deliverables)
        self.assertIn(
            "strategy",
            delivery.intent_deliverables,
        )

    def test_paid_advertising_delivery_contains_budget_and_authorization(self):
        _, delivery = self.build_delivery(
            "Create a paid advertising campaign for an ecommerce store."
        )

        self.assertIn(
            "paid_advertising",
            delivery.intent_deliverables,
        )

        combined = " ".join(
            delivery.campaign_deliverables
            + delivery.intent_deliverables["paid_advertising"]
            + delivery.approvals_required
        ).lower()

        self.assertIn("budget", combined)
        self.assertIn("tracking", combined)
        self.assertIn("authorization", combined)

    def test_lead_generation_delivery_contains_capture_and_nurture(self):
        _, delivery = self.build_delivery(
            "Create a lead generation campaign for a real estate company."
        )

        combined = " ".join(
            delivery.funnel_deliverables
            + delivery.intent_deliverables["lead_generation"]
        ).lower()

        self.assertIn("lead", combined)
        self.assertIn("capture", combined)
        self.assertIn("nurture", combined)

    def test_conversion_optimization_delivery_contains_experiments(self):
        _, delivery = self.build_delivery(
            "Optimize our marketing funnel and conversion rate."
        )

        self.assertIn(
            "conversion_optimization",
            delivery.intent_deliverables,
        )

        combined = " ".join(
            delivery.optimization_deliverables
            + delivery.intent_deliverables["conversion_optimization"]
        ).lower()

        self.assertIn("hypotheses", combined)
        self.assertIn("experiment", combined)
        self.assertIn("measurement", combined)

    def test_marketing_analytics_delivery_contains_insights(self):
        _, delivery = self.build_delivery(
            "Analyze our marketing campaign performance."
        )

        self.assertIn(
            "marketing_analytics",
            delivery.intent_deliverables,
        )

        combined = " ".join(
            delivery.measurement_deliverables
            + delivery.intent_deliverables["marketing_analytics"]
        ).lower()

        self.assertIn("analysis", combined)
        self.assertIn("insights", combined)

    def test_delivery_is_platform_agnostic(self):
        _, delivery = self.build_delivery(
            "Create a paid advertising campaign for an ecommerce store."
        )

        combined = " ".join(
            delivery.campaign_deliverables
            + delivery.intent_deliverables["paid_advertising"]
            + delivery.assumptions
        ).lower()

        self.assertNotIn("meta ads", combined)
        self.assertNotIn("facebook ads", combined)
        self.assertNotIn("google ads", combined)
        self.assertNotIn("tiktok ads", combined)


if __name__ == "__main__":
    unittest.main()
