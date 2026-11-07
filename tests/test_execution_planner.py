import unittest

from app.core.execution_planner import ExecutionPlanner
from app.core.models import Project
from app.core.state import EngineState
from app.tools.registry import ToolRegistry, ToolDefinition
from app.tools.selector import ToolSelectionResult


class ExecutionPlannerTests(unittest.TestCase):

    def setUp(self):
        self.registry = ToolRegistry()

        self.registry.register(
            ToolDefinition(
                name="test_tool",
                description="Test tool.",
                category="test",
                capabilities=["test_capability"],
            )
        )

        self.state = EngineState()
        self.planner = ExecutionPlanner(
            state=self.state,
            registry=self.registry,
        )

        self.project = Project(
            project_id="test-project",
            client_name="Test Client",
            description="Test project",
        )

    def test_selected_tool_becomes_execution_step(self):
        selection = ToolSelectionResult(
            required_capabilities=["test_capability"],
            selected_tools=[self.registry.get("test_tool")],
        )

        plan = self.planner.plan(
            self.project,
            selection,
        )

        self.assertEqual(len(plan.steps), 1)
        self.assertEqual(plan.steps[0].tool_name, "test_tool")
        self.assertEqual(plan.steps[0].arguments, {})

    def test_explicit_arguments_are_preserved(self):
        selection = ToolSelectionResult(
            required_capabilities=["test_capability"],
            selected_tools=[self.registry.get("test_tool")],
        )

        arguments = {
            "test_tool": {
                "value": "hello",
                "count": 3,
            }
        }

        plan = self.planner.plan(
            self.project,
            selection,
            tool_arguments=arguments,
        )

        self.assertEqual(
            plan.steps[0].arguments,
            arguments["test_tool"],
        )

    def test_missing_capability_remains_visible(self):
        selection = ToolSelectionResult(
            required_capabilities=["missing_capability"],
            selected_tools=[],
            missing_capabilities=["missing_capability"],
        )

        plan = self.planner.plan(
            self.project,
            selection,
        )

        self.assertEqual(plan.steps, [])
        self.assertIn(
            "capability:missing_capability",
            plan.missing_tools,
        )


if __name__ == "__main__":
    unittest.main()
