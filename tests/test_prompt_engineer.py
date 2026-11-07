"""Regression tests for prompt engineering."""

import unittest

from app.agents.prompt_engineer import PromptEngineerAgent
from app.core.models import ClientRequest


class PromptEngineerTests(unittest.TestCase):

    def test_creates_structured_prompt_specification(self):
        request = ClientRequest(
            raw_request="Build an automation workflow for processing invoices."
        )

        specification = PromptEngineerAgent().create_prompt(request)

        self.assertEqual(
            specification.task,
            "Build an automation workflow for processing invoices.",
        )
        self.assertEqual(
            specification.role,
            "AI automation assistant",
        )
        self.assertTrue(specification.instructions)
        self.assertTrue(specification.constraints)
        self.assertTrue(specification.evaluation_criteria)
        self.assertIn("ROLE:", specification.prompt_text)
        self.assertIn("CONTEXT:", specification.prompt_text)
        self.assertIn("TASK:", specification.prompt_text)
        self.assertIn("INSTRUCTIONS:", specification.prompt_text)
        self.assertIn("CONSTRAINTS:", specification.prompt_text)
        self.assertIn("OUTPUT FORMAT:", specification.prompt_text)

    def test_prompt_requires_uncertainty_and_no_invented_information(self):
        request = ClientRequest(
            raw_request="Design an automated client onboarding system."
        )

        specification = PromptEngineerAgent().create_prompt(request)

        self.assertIn(
            "If required information is missing, identify it clearly.",
            specification.instructions,
        )
        self.assertIn(
            "Do not invent facts, credentials, or unavailable information.",
            specification.instructions,
        )
        self.assertIn(
            "State uncertainty when the available information is insufficient.",
            specification.constraints,
        )


if __name__ == "__main__":
    unittest.main()
