"""Regression tests for Digital Marketing specification generation."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.marketing_specification import (
    MarketingSpecificationAgent,
)
from app.agents.requirements import RequirementsAgent
from app.agents.architect import ArchitectAgent
from app.core.models import ClientRequest


class MarketingSpecificationTests(unittest.TestCase):

    def setUp(self):
        self.classifier = ClassifierAgent()
        self.requirements = RequirementsAgent()
        self.architect = ArchitectAgent()
        self.specification_agent = MarketingSpecificationAgent()

    def build_specification(self, raw_request):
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
        return classification, specification

    def test_strategy_specification_contains_core_marketing_requirements(self):
        classification, specification = self.build_specification(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("strategy", classification.design_intents)

        self.assertTrue(specification.project_context)
        self.assertTrue(specification.marketing_objectives)
        self.assertTrue(specification.target_audience)
        self.assertTrue(specification.positioning)
        self.assertTrue(specification.messaging)
        self.assertTrue(specification.acquisition_channels)
        self.assertTrue(specification.kpis_measurement)
        self.assertTrue(specification.originality_requirements)
        self.assertTrue(specification.acceptance_criteria)

        self.assertIn("strategy", specification.intent_outputs)

    def test_paid_advertising_specification_is_intent_specific(self):
        classification, specification = self.build_specification(
            "Create a paid advertising campaign for an ecommerce store."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("paid_advertising", classification.design_intents)

        self.assertTrue(specification.paid_advertising)
        self.assertTrue(specification.budget_resources)
        self.assertTrue(specification.tracking_attribution)
        self.assertIn(
            "paid_advertising",
            specification.intent_outputs,
        )

        combined = " ".join(
            specification.paid_advertising
            + specification.intent_outputs["paid_advertising"]
        ).lower()

        self.assertIn("campaign", combined)
        self.assertIn("budget", combined)
        self.assertIn("tracking", combined)

    def test_lead_generation_specification_contains_lead_path(self):
        classification, specification = self.build_specification(
            "Create a lead generation campaign for a real estate company."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("lead_generation", classification.design_intents)

        self.assertTrue(specification.lead_generation)
        self.assertTrue(specification.funnel)
        self.assertIn(
            "lead_generation",
            specification.intent_outputs,
        )

    def test_conversion_and_analytics_intents_combine(self):
        classification, specification = self.build_specification(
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

        self.assertTrue(specification.conversion_optimization)
        self.assertTrue(specification.analytics_insights)

        self.assertIn(
            "conversion_optimization",
            specification.intent_outputs,
        )
        self.assertIn(
            "marketing_analytics",
            specification.intent_outputs,
        )

    def test_marketing_specification_remains_platform_agnostic(self):
        _, specification = self.build_specification(
            "Create a paid advertising campaign for an ecommerce store."
        )

        combined = " ".join(
            specification.paid_advertising
            + specification.platform_requirements
            + specification.intent_outputs.get(
                "paid_advertising",
                [],
            )
        ).lower()

        self.assertNotIn("meta ads", combined)
        self.assertNotIn("facebook ads", combined)
        self.assertNotIn("google ads", combined)
        self.assertNotIn("tiktok ads", combined)


if __name__ == "__main__":
    unittest.main()
