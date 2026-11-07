import unittest

from app.tools.registry import ToolDefinition, ToolRegistry


class ToolRegistryProtectionTests(unittest.TestCase):

    def _tool(self, name="test_tool", protected=False):
        return ToolDefinition(
            name=name,
            description="Test tool",
            category="test",
            capabilities=["test"],
            protected=protected,
        )

    def test_new_tool_can_be_registered(self):
        registry = ToolRegistry()
        tool = self._tool()

        result = registry.register(tool)

        self.assertIs(result, tool)
        self.assertIs(registry.get("test_tool"), tool)

    def test_duplicate_registration_requires_explicit_replace(self):
        registry = ToolRegistry()
        registry.register(self._tool())

        with self.assertRaises(ValueError):
            registry.register(self._tool())

    def test_explicit_replace_is_allowed(self):
        registry = ToolRegistry()
        original = self._tool()
        replacement = self._tool()

        registry.register(original)
        registry.register(replacement, replace=True)

        self.assertIs(registry.get("test_tool"), replacement)

    def test_protected_tool_cannot_be_replaced_without_authorization(self):
        registry = ToolRegistry()
        original = self._tool(protected=True)

        registry.register(original)

        with self.assertRaises(PermissionError):
            registry.register(self._tool(protected=True))

        self.assertIs(registry.get("test_tool"), original)

    def test_protected_tool_requires_protected_replacement(self):
        registry = ToolRegistry()
        registry.register(self._tool(protected=True))

        with self.assertRaises(PermissionError):
            registry.register(self._tool(protected=False), replace=True)

    def test_protected_tool_can_be_replaced_only_explicitly(self):
        registry = ToolRegistry()
        replacement = self._tool(protected=True)

        registry.register(self._tool(protected=True))
        registry.register(replacement, replace=True)

        self.assertIs(registry.get("test_tool"), replacement)

    def test_protected_tool_cannot_be_unregistered(self):
        registry = ToolRegistry()
        registry.register(self._tool(protected=True))

        with self.assertRaises(PermissionError):
            registry.unregister("test_tool")

        self.assertIsNotNone(registry.get("test_tool"))

    def test_unprotected_tool_can_be_unregistered(self):
        registry = ToolRegistry()
        registry.register(self._tool())

        self.assertTrue(registry.unregister("test_tool"))
        self.assertIsNone(registry.get("test_tool"))

    def test_clear_preserves_protected_tools(self):
        registry = ToolRegistry()
        registry.register(self._tool("protected_tool", protected=True))
        registry.register(self._tool("normal_tool"))

        registry.clear()

        self.assertIsNotNone(registry.get("protected_tool"))
        self.assertIsNone(registry.get("normal_tool"))

    def test_foundational_tools_are_protected(self):
        from app.tools.catalog import FOUNDATIONAL_TOOLS

        self.assertTrue(FOUNDATIONAL_TOOLS)
        self.assertTrue(
            all(tool.protected for tool in FOUNDATIONAL_TOOLS)
        )


if __name__ == "__main__":
    unittest.main()
