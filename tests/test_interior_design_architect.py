"""Regression tests for Interior Design architecture specialization."""

import unittest

from app.agents.architect import ArchitectAgent
from app.agents.classifier import ClassifierAgent
from app.agents.requirements import RequirementsAgent
from app.core.models import ClientRequest


class InteriorDesignArchitectTests(unittest.TestCase):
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

    def test_full_interior_design_architecture_is_project_specific(self):
        classification, architecture = self.build_architecture(
            "Create a complete interior design for a modern warm family home "
            "including space planning, furniture, materials, lighting, and a mood board."
        )

        self.assertIn("interior_design", classification.categories)
        self.assertIn("full_interior_design", classification.design_intents)

        self.assertTrue(
            any(
                "project-specific interior concept" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "functional zoning" in item.lower()
                for item in architecture.components
            )
        )
        self.assertTrue(
            any(
                "mood board" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_living_room_architecture_is_intent_specific(self):
        classification, architecture = self.build_architecture(
            "Design my living room with comfortable seating, warm lighting, "
            "natural materials, and a modern atmosphere."
        )

        self.assertIn("interior_design", classification.categories)
        self.assertIn("living_room", classification.design_intents)

        self.assertTrue(
            any(
                "living-room seating" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_space_planning_architecture_prioritizes_measurements_and_circulation(self):
        classification, architecture = self.build_architecture(
            "Plan the layout of a new office with accurate measurements, "
            "functional zones, circulation paths, and furniture clearances."
        )

        self.assertIn("interior_design", classification.categories)
        self.assertIn("space_planning", classification.design_intents)

        self.assertTrue(
            any(
                "measurements" in item.lower()
                or "dimensions" in item.lower()
                for item in architecture.workflow_steps
            )
        )
        self.assertTrue(
            any(
                "circulation" in item.lower()
                for item in architecture.workflow_steps
            )
        )

    def test_interior_architecture_includes_professional_tool_handoff(self):
        _, architecture = self.build_architecture(
            "Redesign my bedroom and prepare the design for professional "
            "3D modelling and visualization."
        )

        combined = " ".join(
            architecture.components
            + architecture.workflow_steps
            + architecture.data_flow
            + architecture.integrations
        ).lower()

        self.assertIn("professional interior-design", combined)
        self.assertIn("coohom", combined)
        self.assertIn("sketchup", combined)
        self.assertIn("revit", combined)
        self.assertIn("autocad", combined)

    def test_interior_architecture_does_not_claim_external_execution(self):
        _, architecture = self.build_architecture(
            "Create a kitchen interior design and prepare it for Coohom, "
            "Revit, and AutoCAD workflows."
        )

        combined = " ".join(
            architecture.components
            + architecture.workflow_steps
            + architecture.data_flow
            + architecture.integrations
        ).lower()

        self.assertNotIn("completed coohom execution", combined)
        self.assertNotIn("completed revit execution", combined)
        self.assertNotIn("completed autocad execution", combined)
        self.assertNotIn("rendered successfully in coohom", combined)


if __name__ == "__main__":
    unittest.main()
