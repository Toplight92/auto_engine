"""Regression tests for domain-specific requirements enrichment."""

import unittest

from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class DomainRequirementsTests(unittest.TestCase):
    """Verify that classification domains enrich requirements correctly."""

    def test_figma_request_gets_figma_specific_requirements(self):
        request = ClientRequest(
            raw_request=(
                "Build an automation system that creates and updates "
                "mobile app designs in Figma from client briefs."
            ),
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design", "figma_automation"],
        )

        self.assertIn(
            "figma_automation",
            assessment.domain_requirements,
        )

        figma_questions = assessment.domain_requirements[
            "figma_automation"
        ]

        self.assertTrue(
            any("Figma" in question for question in figma_questions)
        )

        self.assertTrue(
            any(
                "design system" in question.lower()
                or "design-system" in question.lower()
                for question in figma_questions
            )
        )

        self.assertTrue(
            any(
                "review" in question.lower()
                for question in figma_questions
            )
        )

    def test_interior_design_gets_space_and_visual_requirements(self):
        request = ClientRequest(
            raw_request="Create an interior design automation workflow.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["interior_design"],
        )

        questions = assessment.domain_requirements["interior_design"]

        self.assertTrue(
            any(
                "dimensions" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "visual" in question.lower()
                for question in questions
            )
        )

    def test_web_design_gets_website_specific_requirements(self):
        request = ClientRequest(
            raw_request="Design a professional website for a real estate company.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["web_design"],
        )

        self.assertIn(
            "web_design",
            assessment.domain_requirements,
        )

        questions = assessment.domain_requirements["web_design"]

        self.assertTrue(
            any(
                "website" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "responsive" in question.lower()
                or "accessibility" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "seo" in question.lower()
                or "analytics" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "functionality" in question.lower()
                or "integrations" in question.lower()
                for question in questions
            )
        )

    def test_graphic_design_gets_design_specific_requirements(self):
        request = ClientRequest(
            raw_request="Create a promotional flyer for a real estate company.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["graphic_design"],
        )

        self.assertIn(
            "graphic_design",
            assessment.domain_requirements,
        )

        questions = assessment.domain_requirements["graphic_design"]

        self.assertTrue(
            any(
                "graphic design" in question.lower()
                or "flyer" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "audience" in question.lower()
                or "purpose" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "brand" in question.lower()
                or "visual style" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "dimensions" in question.lower()
                or "resolution" in question.lower()
                or "format" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any(
                "platform" in question.lower()
                or "print" in question.lower()
                or "social media" in question.lower()
                for question in questions
            )
        )

    def test_ui_ux_mobile_app_intent_selects_relevant_requirements(self):
        request = ClientRequest(
            raw_request="Design the UI/UX for a mobile banking app.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
            ["mobile_app"],
        )

        questions = assessment.domain_requirements["ui_ux_design"]

        self.assertEqual(len(questions), 16)

        self.assertTrue(
            any("platform" in question.lower() for question in questions)
        )

        self.assertTrue(
            any(
                "adapt across screen sizes" in question.lower()
                or "responsive" in question.lower()
                for question in questions
            )
        )

        self.assertTrue(
            any("accessibility" in question.lower() for question in questions)
        )

        self.assertFalse(
            any("trigger" in question.lower() for question in questions)
        )

        self.assertFalse(
            any("automation" in question.lower() for question in questions)
        )

    def test_ui_ux_multiple_intents_combine_requirements(self):
        request = ClientRequest(
            raw_request="Create a high-fidelity prototype for a mobile app.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
            ["mobile_app", "prototype"],
        )

        questions = assessment.domain_requirements["ui_ux_design"]

        self.assertGreater(len(questions), 16)

        self.assertTrue(
            any("platform" in question.lower() for question in questions)
        )

        self.assertTrue(
            any("prototype" in question.lower() for question in questions)
        )

    def test_ui_ux_two_argument_call_remains_backward_compatible(self):
        request = ClientRequest(
            raw_request="Design the UI/UX for a mobile banking app.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
        )

        questions = assessment.domain_requirements["ui_ux_design"]

        self.assertEqual(len(questions), 22)

        self.assertTrue(
            any("research" in question.lower() for question in questions)
        )

        self.assertTrue(
            any("technical" in question.lower() for question in questions)
        )

        self.assertTrue(
            any("redesign" in question.lower() for question in questions)
        )

    def test_unknown_domain_does_not_create_requirements(self):
        request = ClientRequest(
            raw_request="Build a general automation workflow.",
            client_name="Test Client",
        )

        agent = RequirementsAgent()
        assessment = agent.analyze(request)

        before = dict(assessment.domain_requirements)

        assessment = agent.enrich_for_classification(
            assessment,
            ["unknown_domain"],
        )

        self.assertEqual(
            assessment.domain_requirements,
            before,
        )


if __name__ == "__main__":
    unittest.main()
