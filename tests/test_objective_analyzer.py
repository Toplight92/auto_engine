"""Tests for objective-to-capability decomposition."""

import unittest

from app.upgrade.objective_analyzer import ObjectiveCapabilityAnalyzer


class ObjectiveCapabilityAnalyzerTests(unittest.TestCase):

    def setUp(self):
        self.analyzer = ObjectiveCapabilityAnalyzer()

    def test_linkedin_optimization_expands_into_functional_capabilities(self):
        result = self.analyzer.analyze("Optimize my LinkedIn presence.")

        self.assertEqual(result.platform, "linkedin")
        self.assertEqual(result.intent, "profile_or_presence_optimization")
        self.assertIn("linkedin_profile_analysis", result.required_capabilities)
        self.assertIn("content_strategy", result.required_capabilities)
        self.assertIn("linkedin_content_optimization", result.required_capabilities)
        self.assertIn("linkedin_performance_analytics", result.required_capabilities)
        self.assertTrue(result.approval_required_capabilities)
        self.assertFalse(result.needs_clarification)

    def test_scheduling_requires_explicit_write_approval(self):
        result = self.analyzer.analyze(
            "Schedule LinkedIn posts for my business."
        )

        self.assertIn("linkedin_content_scheduling", result.required_capabilities)
        self.assertIn(
            "linkedin_content_scheduling",
            result.approval_required_capabilities,
        )

    def test_read_only_profile_review_does_not_request_write_permission(self):
        result = self.analyzer.analyze("Analyze my LinkedIn profile.")

        self.assertEqual(
            result.required_capabilities,
            ["linkedin_profile_analysis"],
        )
        # Read-only access to an external account still requires user consent.
        self.assertEqual(
            result.approval_required_capabilities,
            ["linkedin_profile_analysis"],
        )

    def test_unknown_platform_is_not_guessed(self):
        result = self.analyzer.analyze("Optimize my professional presence.")

        self.assertEqual(result.platform, "")
        self.assertTrue(result.needs_clarification)
        self.assertEqual(result.required_capabilities, [])

    def test_model_decomposition_handles_an_unfamiliar_platform(self):
        from types import SimpleNamespace

        class FakeReasoner:
            def analyze_objective(self, objective):
                return SimpleNamespace(
                    success=True,
                    platform="notion",
                    intent="workspace_automation",
                    capabilities=[
                        SimpleNamespace(
                            name="notion_page_analysis",
                            purpose="Read and analyze workspace pages.",
                            permission="external_read",
                        ),
                        SimpleNamespace(
                            name="notion_page_creation",
                            purpose="Create pages in the workspace.",
                            permission="external_write",
                        ),
                    ],
                    missing_context=[],
                )

        result = self.analyzer.analyze(
            "Build a project tracking workspace.",
            reasoner=FakeReasoner(),
        )

        self.assertEqual(result.platform, "notion")
        self.assertIn("notion_page_analysis", result.required_capabilities)
        self.assertIn("notion_page_creation", result.required_capabilities)
        self.assertEqual(
            result.approval_required_capabilities,
            ["notion_page_analysis", "notion_page_creation"],
        )
        self.assertFalse(result.needs_clarification)

    def test_model_cannot_inject_invalid_capability_names(self):
        from types import SimpleNamespace

        class FakeReasoner:
            def analyze_objective(self, objective):
                return SimpleNamespace(
                    success=True,
                    platform="notion",
                    intent="workspace_automation",
                    capabilities=[
                        SimpleNamespace(
                            name="run arbitrary code; rm -rf",
                            purpose="Invalid capability name.",
                            permission="external_write",
                        )
                    ],
                    missing_context=[],
                )

        result = self.analyzer.analyze(
            "Build a project tracking workspace.",
            reasoner=FakeReasoner(),
        )

        self.assertEqual(result.required_capabilities, [])
        self.assertTrue(result.needs_clarification)

    def test_empty_objective_is_rejected(self):
        with self.assertRaises(ValueError):
            self.analyzer.analyze("   ")


if __name__ == "__main__":
    unittest.main()
