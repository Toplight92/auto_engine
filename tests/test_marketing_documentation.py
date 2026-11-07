"""Regression tests for Digital Marketing documentation."""

import unittest

from app.agents.architect import ArchitectAgent
from app.agents.classifier import ClassifierAgent
from app.agents.marketing_documentation import (
    MarketingDocumentationAgent,
)
from app.agents.marketing_qa import MarketingQAAgent
from app.agents.marketing_specification import MarketingSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class MarketingDocumentationTests(unittest.TestCase):

    def setUp(self):
        self.classifier = ClassifierAgent()
        self.requirements = RequirementsAgent()
        self.architect = ArchitectAgent()
        self.specification_agent = MarketingSpecificationAgent()
        self.qa_agent = MarketingQAAgent()
        self.documentation_agent = MarketingDocumentationAgent()

    def build_documentation(self, raw_request):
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

        return classification, documentation

    def test_strategy_documentation_contains_core_sections(self):
        classification, documentation = self.build_documentation(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertIn("strategy", classification.design_intents)

        self.assertTrue(documentation.project_context)
        self.assertTrue(documentation.executive_summary)
        self.assertTrue(documentation.strategy_summary)
        self.assertTrue(documentation.audience_and_positioning)
        self.assertTrue(documentation.channel_plan)
        self.assertTrue(documentation.measurement_and_analytics)
        self.assertTrue(documentation.qa_summary)
        self.assertTrue(documentation.handoff_notes)

        self.assertIn(
            "strategy",
            documentation.intent_outputs,
        )

    def test_paid_advertising_documentation_is_intent_specific(self):
        classification, documentation = self.build_documentation(
            "Create a paid advertising campaign for an ecommerce store."
        )

        self.assertIn(
            "paid_advertising",
            classification.design_intents,
        )
        self.assertIn(
            "paid_advertising",
            documentation.intent_outputs,
        )

        combined = " ".join(
            documentation.intent_outputs["paid_advertising"]
            + documentation.campaign_plan
        ).lower()

        self.assertIn("campaign", combined)
        self.assertIn("budget", combined)
        self.assertIn("tracking", combined)

    def test_lead_generation_documentation_contains_funnel_path(self):
        classification, documentation = self.build_documentation(
            "Create a lead generation campaign for a real estate company."
        )

        self.assertIn(
            "lead_generation",
            classification.design_intents,
        )
        self.assertIn(
            "lead_generation",
            documentation.intent_outputs,
        )

        combined = " ".join(
            documentation.intent_outputs["lead_generation"]
            + documentation.funnel_and_customer_journey
        ).lower()

        self.assertIn("lead", combined)
        self.assertIn("capture", combined)
        self.assertIn("nurture", combined)

    def test_conversion_and_analytics_documentation_combine(self):
        classification, documentation = self.build_documentation(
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
            documentation.intent_outputs,
        )
        self.assertIn(
            "marketing_analytics",
            documentation.intent_outputs,
        )

        self.assertTrue(documentation.optimization_plan)
        self.assertTrue(documentation.measurement_and_analytics)

    def test_documentation_preserves_project_specificity(self):
        _, documentation = self.build_documentation(
            "Create a digital marketing strategy for a fintech product."
        )

        self.assertIn(
            "fintech",
            documentation.project_context.lower(),
        )

        combined = " ".join(
            documentation.strategy_summary
            + documentation.handoff_notes
        ).lower()

        self.assertIn("business", combined)
        self.assertIn("audience", combined)

    def test_documentation_remains_platform_agnostic(self):
        _, documentation = self.build_documentation(
            "Create a paid advertising campaign for an ecommerce store."
        )

        combined = " ".join(
            documentation.intent_outputs["paid_advertising"]
            + documentation.campaign_plan
            + documentation.handoff_notes
        ).lower()

        self.assertNotIn("meta ads", combined)
        self.assertNotIn("facebook ads", combined)
        self.assertNotIn("google ads", combined)
        self.assertNotIn("tiktok ads", combined)


if __name__ == "__main__":
    unittest.main()
