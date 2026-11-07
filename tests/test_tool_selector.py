import unittest

from app.tools.registry import ToolDefinition, ToolRegistry
from app.tools.selector import ToolSelector
from app.tools.executor import ToolExecutor


class ToolSelectorTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.executor = ToolExecutor(registry=self.registry)

    def test_selects_tool_for_required_capability(self):
        self.registry.register(
            ToolDefinition(
                name="email_tool",
                description="Send email.",
                category="communication",
                capabilities=["email"],
            )
        )
        self.executor.register_implementation("email_tool", lambda **kwargs: True)

        selector = ToolSelector(registry=self.registry, executor=self.executor)
        result = selector.select(["email"])

        self.assertEqual(result.missing_capabilities, [])
        self.assertEqual(len(result.selected_tools), 1)
        self.assertEqual(result.selected_tools[0].name, "email_tool")

    def test_missing_capability_is_reported(self):
        selector = ToolSelector(registry=self.registry, executor=self.executor)

        result = selector.select(["email"])

        self.assertEqual(result.selected_tools, [])
        self.assertEqual(result.missing_capabilities, ["email"])

    def test_disabled_tool_is_not_selected(self):
        self.registry.register(
            ToolDefinition(
                name="email_tool",
                description="Send email.",
                category="communication",
                capabilities=["email"],
                enabled=False,
            )
        )

        selector = ToolSelector(registry=self.registry, executor=self.executor)
        result = selector.select(["email"])

        self.assertEqual(result.selected_tools, [])
        self.assertEqual(result.missing_capabilities, ["email"])

    def test_same_tool_is_selected_only_once(self):
        self.registry.register(
            ToolDefinition(
                name="workflow_tool",
                description="Workflow automation.",
                category="automation",
                capabilities=["workflow_engine", "workflow_automation"],
            )
        )
        self.executor.register_implementation(
            "workflow_tool", lambda **kwargs: True
        )

        selector = ToolSelector(registry=self.registry, executor=self.executor)
        result = selector.select(
            ["workflow_engine", "workflow_automation"]
        )

        self.assertEqual(len(result.selected_tools), 1)
        self.assertEqual(result.selected_tools[0].name, "workflow_tool")

    def test_approval_requirement_is_reported(self):
        self.registry.register(
            ToolDefinition(
                name="payment_tool",
                description="Process payments.",
                category="finance",
                capabilities=["payment"],
                requires_approval=True,
            )
        )
        self.executor.register_implementation(
            "payment_tool", lambda **kwargs: True
        )

        selector = ToolSelector(registry=self.registry, executor=self.executor)
        result = selector.select(["payment"])

        self.assertEqual(len(result.selected_tools), 1)
        self.assertEqual(
            result.approval_required_tools,
            ["payment_tool"],
        )

    def test_metadata_only_tool_is_not_selected(self):
        self.registry.register(
            ToolDefinition(
                name="figma_automation_platform",
                description="Figma automation metadata.",
                category="design",
                capabilities=["figma_automation"],
                enabled=True,
            )
        )

        selector = ToolSelector(
            registry=self.registry,
            executor=self.executor,
        )
        result = selector.select(["figma_automation"])

        self.assertEqual(result.selected_tools, [])
        self.assertEqual(result.missing_capabilities, ["figma_automation"])



    def test_llm_is_selectable_when_real_implementation_is_registered(self):
        from app.tools.implementations.llm import execute_llm

        self.registry.register(
            ToolDefinition(
                name="llm",
                description="Local LLM reasoning.",
                category="ai",
                capabilities=["llm", "ai", "reasoning", "text_generation"],
                protected=True,
            )
        )
        self.executor.register_implementation("llm", execute_llm)

        selector = ToolSelector(
            registry=self.registry,
            executor=self.executor,
        )
        result = selector.select(["llm"])

        self.assertEqual(result.missing_capabilities, [])
        self.assertEqual(len(result.selected_tools), 1)
        self.assertEqual(result.selected_tools[0].name, "llm")


if __name__ == "__main__":
    unittest.main()
