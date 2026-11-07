"""Regression tests for Digital Marketing architecture specialization."""

import unittest

from app.agents.architect import ArchitectAgent
from app.agents.classifier import ClassifierAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class DigitalMarketingArchitectTests(unittest.TestCase):

    def setUp(self):
        self.classifier = ClassifierAgent()
        self.requirements = RequirementsAgent()
        self.architect = ArchitectAgent()

    def build_architecture(self, raw_request):
        request = ClientRequest(raw_request=raw_request)
        classification = self.classifier.classify(request)
        assessment = self.requirements.analyze(request)
        architecture = self.architect.design(
            request,
            classification,
            assessment,
        )
        return classification, architecture

    def test_strategy_architecture_is_marketing_specific(self):
        classification, architecture = self.build_architecture(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("strategy", classification.design_intents)

        self.assertTrue(
            any(
                "marketing-strategy" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "audience" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "business objective" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_paid_advertising_adds_paid_media_architecture(self):
        classification, architecture = self.build_architecture(
            "Create a paid advertising campaign for an ecommerce store."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("paid_advertising", classification.design_intents)

        self.assertTrue(
            any(
                "paid-media" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "budget" in item.lower()
                for item in architecture.workflow_steps
            )
        )
        self.assertTrue(
            any(
                "platform-agnostic execution" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_lead_generation_adds_lead_capture_architecture(self):
        classification, architecture = self.build_architecture(
            "Create a lead generation campaign for a real estate company."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("lead_generation", classification.design_intents)

        self.assertTrue(
            any(
                "lead-source" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "lead-capture" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "lead generation" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_multiple_marketing_intents_combine(self):
        classification, architecture = self.build_architecture(
            "Analyze our marketing campaign performance and optimize conversion rate."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn(
            "conversion_optimization",
            classification.design_intents,
        )
        self.assertIn(
            "marketing_analytics",
            classification.design_intents,
        )

        self.assertTrue(
            any(
                "conversion-funnel" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "marketing analytics" in item.lower()
                for item in architecture.components
            )
        )

    def test_marketing_architecture_is_platform_agnostic(self):
        _, architecture = self.build_architecture(
            "Create a paid advertising campaign for an ecommerce store."
        )

        combined = " ".join(
            architecture.components
            + architecture.workflow_steps
            + architecture.data_flow
        ).lower()

        self.assertNotIn("meta ads", combined)
        self.assertNotIn("facebook ads", combined)
        self.assertNotIn("google ads", combined)
        self.assertNotIn("tiktok ads", combined)


if __name__ == "__main__":
    unittest.main()
