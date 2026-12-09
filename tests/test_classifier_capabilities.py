"""Regression tests for classifier capability mapping."""

import unittest

from app.agents.classifier import ClassifierAgent
from app.core.models import ClientRequest
from app.upgrade.capability_audit import CapabilityAuditor
from app.tools.selector import ToolSelector
from app.tools.registry import ToolDefinition, ToolRegistry
from app.tools.executor import ToolExecutor


class ClassifierCapabilityTests(unittest.TestCase):

    def test_ai_agent_does_not_require_internal_tool_registry(self):
        request = ClientRequest(
            raw_request=(
                "Build an autonomous AI agent that can research "
                "information and automate tasks."
            )
        )

        classification = ClassifierAgent().classify(request)

        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        registry.register(
            ToolDefinition(
                name="test_llm",
                description="Test LLM implementation.",
                category="ai",
                capabilities=["llm"],
                enabled=True,
            )
        )
        registry.register(
            ToolDefinition(
                name="test_workflow_engine",
                description="Test workflow implementation.",
                category="automation",
                capabilities=["workflow_engine"],
                enabled=True,
            )
        )

        executor.register_implementation(
            "test_llm",
            lambda **kwargs: {"success": True},
        )
        executor.register_implementation(
            "test_workflow_engine",
            lambda **kwargs: {"success": True},
        )

        audit = CapabilityAuditor(
            registry=registry,
            executor=executor,
        ).audit(classification.required_capabilities)

        self.assertIn("llm", classification.required_capabilities)
        self.assertIn(
            "workflow_engine",
            classification.required_capabilities,
        )
        self.assertNotIn(
            "tool_registry",
            classification.required_capabilities,
        )
        self.assertNotIn("llm", audit.missing_capabilities)
        self.assertNotIn(
            "workflow_engine",
            audit.missing_capabilities,
        )


    def test_workflow_controller_is_required_for_workflow_based_specialists(self):
        classifier = ClassifierAgent()
        cases = [
            ("Build CRM automation for new leads and customer follow-up.", "crm_automation"),
            ("Build a customer chatbot that automates follow-up messages.", "chatbot"),
            ("Create document automation to process incoming client forms.", "document_automation"),
            ("Build an autonomous AI agent to research and automate tasks.", "ai_agent"),
        ]
        for raw_request, expected_category in cases:
            with self.subTest(category=expected_category):
                classification = classifier.classify(
                    ClientRequest(raw_request=raw_request)
                )
                self.assertIn(expected_category, classification.categories)
                self.assertIn("workflow_engine", classification.required_capabilities)

    def test_graphic_design_requests_classify_correctly(self):
        """Graphic Design requests must map to the graphic_design capability."""

        classifier = ClassifierAgent()

        requests = [
            "Create a promotional flyer for my real estate company.",
            "Design an Instagram marketing creative for a new property.",
            "Create a business card for my company.",
        ]

        for text in requests:
            request = ClientRequest(
                raw_request=text,
                client_name="Graphic Design Test Client",
            )

            classification = classifier.classify(request)

            self.assertIn(
                "graphic_design",
                classification.categories,
            )
            self.assertIn(
                "graphic_design",
                classification.required_capabilities,
            )

    def test_3d_and_cad_design_requests_classify_correctly(self):
        """3D visualization and CAD requests must preserve their specific intents."""
        classifier = ClassifierAgent()

        cases = [
            (
                "Create a 3D architectural render of my house",
                ["3d_visualization"],
                ["architectural_visualization"],
            ),
            (
                "Design a modern living room and render it in 3D",
                ["interior_design", "3d_visualization"],
                ["general_interior_design", "interior_visualization"],
            ),
            (
                "Create an AutoCAD floor plan and export it to DWG",
                ["cad_design"],
                ["architectural_drawing", "cad_conversion_export"],
            ),
            (
                "Build a Revit BIM model for this building",
                ["cad_design"],
                ["bim_modeling"],
            ),
        ]

        for text, expected_categories, expected_intents in cases:
            classification = classifier.classify(
                ClientRequest(raw_request=text)
            )

            for category in expected_categories:
                self.assertIn(category, classification.categories)

            for intent in expected_intents:
                self.assertIn(intent, classification.design_intents)

    def test_ui_ux_design_is_available_as_internal_capability(self):
        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        audit = CapabilityAuditor(
            registry=registry,
            executor=executor,
        ).audit(["ui_ux_design"])

        self.assertIn(
            "ui_ux_design",
            audit.available_capabilities,
        )
        self.assertNotIn(
            "ui_ux_design",
            audit.missing_capabilities,
        )
        self.assertEqual(
            audit.matches[0].matching_tools,
            [],
        )

    def test_ui_ux_design_is_not_forced_into_tool_selection(self):
        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        result = ToolSelector(
            registry=registry,
            executor=executor,
        ).select(["ui_ux_design"])

        self.assertEqual(result.selected_tools, [])
        self.assertEqual(result.missing_capabilities, [])
        self.assertEqual(result.approval_required_tools, [])


    def test_enabled_callable_tool_is_available(self):
        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        registry.register(
            ToolDefinition(
                name="test_api",
                description="Test executable API adapter.",
                category="integration",
                capabilities=["test_capability"],
                enabled=True,
            )
        )
        executor.register_implementation(
            "test_api",
            lambda **kwargs: {"success": True},
        )

        audit = CapabilityAuditor(
            registry=registry,
            executor=executor,
        ).audit(["test_capability"])

        self.assertIn("test_capability", audit.available_capabilities)
        self.assertNotIn("test_capability", audit.missing_capabilities)
        self.assertEqual(
            audit.matches[0].matching_tools,
            ["test_api"],
        )

    def test_enabled_metadata_only_tool_is_missing(self):
        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        registry.register(
            ToolDefinition(
                name="metadata_only_adapter",
                description="Metadata without an executable implementation.",
                category="integration",
                capabilities=["metadata_capability"],
                enabled=True,
            )
        )

        audit = CapabilityAuditor(
            registry=registry,
            executor=executor,
        ).audit(["metadata_capability"])

        self.assertNotIn(
            "metadata_capability",
            audit.available_capabilities,
        )
        self.assertIn(
            "metadata_capability",
            audit.missing_capabilities,
        )
        self.assertEqual(
            audit.matches[0].matching_tools,
            [],
        )

    def test_disabled_callable_tool_is_missing(self):
        registry = ToolRegistry()
        executor = ToolExecutor(registry=registry)

        registry.register(
            ToolDefinition(
                name="disabled_api",
                description="Disabled executable API adapter.",
                category="integration",
                capabilities=["disabled_capability"],
                enabled=False,
            )
        )
        executor.register_implementation(
            "disabled_api",
            lambda **kwargs: {"success": True},
        )

        audit = CapabilityAuditor(
            registry=registry,
            executor=executor,
        ).audit(["disabled_capability"])

        self.assertNotIn(
            "disabled_capability",
            audit.available_capabilities,
        )
        self.assertIn(
            "disabled_capability",
            audit.missing_capabilities,
        )
        self.assertEqual(
            audit.matches[0].matching_tools,
            [],
        )



    def test_graphic_design_intents_are_detected(self):
        """Graphic Design requests must preserve their specific design intents."""
        classifier = ClassifierAgent()

        cases = [
            (
                "Create a promotional flyer for my real estate company.",
                ["flyer"],
            ),
            (
                "Design a logo for my fashion brand.",
                ["logo"],
            ),
            (
                "Create a flyer and logo for my restaurant.",
                ["flyer", "logo"],
            ),
            (
                "Design an Instagram marketing creative for a new property.",
                ["social_media_creative", "marketing_creative"],
            ),
            (
                "Create a business card for my company.",
                ["business_card"],
            ),
            (
                "I need some graphic design for my company.",
                ["general_graphic_design"],
            ),
        ]

        for text, expected_intents in cases:
            classification = classifier.classify(
                ClientRequest(
                    raw_request=text,
                    client_name="Graphic Design Intent Test Client",
                )
            )

            self.assertIn(
                "graphic_design",
                classification.required_capabilities,
            )

            self.assertEqual(
                classification.design_intents,
                expected_intents,
                msg=f"Unexpected intents for request: {text}",
            )

if __name__ == "__main__":
    unittest.main()
