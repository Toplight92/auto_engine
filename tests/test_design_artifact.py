"""Tests for structured UI/UX design artifact generation."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.agents.design_artifact import UIDesignArtifactAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.requirements import RequirementsAgent
from app.agents.architect import ArchitectAgent
from app.core.models import ClientRequest


class UIDesignArtifactTests(unittest.TestCase):
    def _build(self, raw_request):
        request = ClientRequest(
            raw_request=raw_request,
            client_name="Design Artifact Test Client",
            source="design_artifact_test",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()
        specification_agent = UIDesignSpecificationAgent()
        artifact_agent = UIDesignArtifactAgent()

        assessment = requirements_agent.analyze(request)
        classification = classifier_agent.classify(
            request,
            assessment,
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
            classification.design_intents,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        specification = specification_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        )

        artifact = artifact_agent.generate(
            request=request,
            classification=classification,
            specification=specification,
        )

        return classification, specification, artifact

    def test_mobile_app_artifacts_are_project_specific(self):
        classification, specification, artifact = self._build(
            "Design a mobile banking app for small business owners."
        )

        self.assertIn("ui_ux_design", classification.categories)
        self.assertIn("mobile_app", classification.design_intents)
        self.assertIn(
            "Design a mobile banking app for small business owners.",
            artifact.project_context,
        )
        self.assertIn("mobile_app", artifact.intent_artifacts)
        self.assertTrue(artifact.screens)

    def test_dashboard_artifacts_are_not_automation(self):
        classification, specification, artifact = self._build(
            "Design a financial analytics dashboard for finance managers."
        )

        self.assertIn("dashboard", classification.design_intents)
        self.assertIn("dashboard", artifact.intent_artifacts)
        self.assertFalse(
            any(
                "automation engine" in item.lower()
                for item in artifact.components
            )
        )

    def test_redesign_artifacts_preserve_redesign_context(self):
        classification, specification, artifact = self._build(
            "Redesign the customer portal UX while preserving existing account workflows."
        )

        self.assertIn("redesign", classification.design_intents)
        self.assertIn("redesign", artifact.intent_artifacts)
        self.assertTrue(
            any(
                "preservation" in item.lower()
                for item in artifact.intent_artifacts["redesign"]
            )
        )

    def test_design_system_artifacts_are_generated(self):
        classification, specification, artifact = self._build(
            "Create a design system for a healthcare web application."
        )

        self.assertIn("design_system", classification.design_intents)
        self.assertIn("design_system", artifact.intent_artifacts)
        self.assertTrue(artifact.design_tokens)

    def test_originality_constraints_are_preserved(self):
        classification, specification, artifact = self._build(
            "Design a distinctive mobile finance application."
        )

        self.assertTrue(artifact.originality_constraints)
        self.assertTrue(
            any(
                "project" in item.lower()
                for item in artifact.originality_constraints
            )
        )


if __name__ == "__main__":
    unittest.main()
