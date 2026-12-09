"""Regression tests for Auto Engine's controlled implementation engine."""

import unittest

from app.core.implementation import ImplementationEngine
from app.core.models import Project
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolDefinition, ToolRegistry
from app.tools.selector import ToolSelectionResult


class ImplementationEngineTests(unittest.TestCase):
    def test_reference_database_execution_is_marked_simulated(self):
        from app.tools.implementations.foundational import execute_database

        result = execute_database(
            operation="create",
            execution_context={"project_id": "project-1"},
        )

        self.assertEqual(result["status"], "simulated")
        self.assertEqual(result["execution_mode"], "reference")
        self.assertEqual(result["backend"], "local_reference")

    def test_crm_without_provider_credentials_is_not_simulated(self):
        from unittest.mock import patch
        from app.tools.implementations.foundational import execute_crm

        with patch.dict("os.environ", {"AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN": ""}):
            result = execute_crm(
                operation="create_contact",
                properties={"email": "client@example.com"},
                execution_context={"project_id": "project-1"},
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "provider_unconfigured")
        self.assertEqual(result["provider"], "hubspot")
        self.assertFalse(result["provider_contacted"])

    def test_unmapped_workflow_steps_are_not_executed_or_marked_successful(self):
        from app.tools.implementations.foundational import execute_workflow_engine

        class Workflow:
            name = "test-workflow"
            steps = ["step-1", "step-2"]

        result = execute_workflow_engine(
            workflow=Workflow(),
            execution_context={"project_id": "project-1"},
        )

        self.assertEqual(result["status"], "NO_EXECUTABLE_STEPS")
        self.assertEqual(result["execution_mode"], "controlled_local")
        self.assertFalse(result["provider_contacted"])
        self.assertEqual(len(result["step_results"]), 2)
        self.assertTrue(all(
            step["status"] == "design_only"
            for step in result["step_results"]
        ))


    """Verify controlled implementation behavior."""

    def setUp(self):
        self.registry = ToolRegistry()
        self.executor = ToolExecutor(registry=self.registry)
        self.state = EngineState()
        self.memory = ProjectMemory()

        self.registry.register(
            ToolDefinition(
                name="test_tool",
                description="Test implementation tool.",
                category="test",
                capabilities=["testing"],
                permissions=["test"],
                enabled=True,
                requires_approval=False,
            )
        )

        self.engine = ImplementationEngine(
            state=self.state,
            project_memory=self.memory,
            tool_executor_instance=self.executor,
        )

        self.project = Project(
            project_id="test-project",
            client_name="Test Client",
            description="Implementation test project.",
        )

    def _selection(self, tool):
        return ToolSelectionResult(
            required_capabilities=["testing"],
            selected_tools=[tool],
            missing_capabilities=[],
        )

    def test_selected_tool_executes(self):
        """A selected tool with an implementation executes successfully."""

        self.executor.register_implementation(
            "test_tool",
            lambda: "executed",
        )

        tool = self.registry.get("test_tool")
        result = self.engine.implement(
            self.project,
            self._selection(tool),
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, "IMPLEMENTED")
        self.assertEqual(result.implemented_tools, ["test_tool"])
        self.assertEqual(result.failed_tools, [])
        self.assertEqual(result.pending_tools, [])

        self.assertEqual(
            self.project.agent_outputs["implementation"]["status"],
            "IMPLEMENTED",
        )

    def test_dry_run_is_pending_not_implemented(self):
        self.executor.register_implementation(
            "test_tool",
            lambda: {"success": True, "status": "DRY_RUN_READY", "dry_run": True},
        )
        tool = self.registry.get("test_tool")
        result = self.engine.implement(self.project, self._selection(tool))
        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertEqual(result.pending_tools, ["test_tool"])
        self.assertEqual(result.implemented_tools, [])
        self.assertEqual(result.results[0]["status"], "dry_run_ready")

    def test_persisted_execution_output_is_sanitized(self):
        """Persisted implementation data must not retain raw output or context."""
        captured = {}

        def sensitive_tool(**kwargs):
            return {
                "token": "secret-token",
                "body": "private provider response",
            }

        self.executor.register_implementation(
            "test_tool",
            sensitive_tool,
        )
        tool = self.registry.get("test_tool")

        result = self.engine.implement(
            self.project,
            self._selection(tool),
            execution_context={
                "project_id": "test-project",
                "secret": "should-not-persist",
            },
        )

        self.assertTrue(result.success)

        # The live result must remain intact for the caller.
        self.assertEqual(
            result.results[0]["output"]["token"],
            "secret-token",
        )

        # Persisted project state must contain only the redacted projection.
        persisted = self.project.agent_outputs["implementation"]
        self.assertNotIn("execution_context", persisted)
        self.assertEqual(
            persisted["results"][0]["output"],
            "[redacted_for_persistence]",
        )

        # Event history must use the same sanitized projection.
        history = self.memory.get_history(self.project.project_id)
        implementation_events = [
            event for event in history
            if event.get("event_type") == "implementation_attempt"
        ]
        self.assertTrue(implementation_events)

        event_details = implementation_events[-1]["details"]
        self.assertNotIn("execution_context", event_details)
        self.assertEqual(
            event_details["results"][0]["output"],
            "[redacted_for_persistence]",
        )

    def test_selected_tool_receives_execution_arguments(self):
        """Selected tools must receive explicitly supplied execution arguments."""

        self.executor.register_implementation(
            "test_tool",
            lambda value: value * 2,
        )

        tool = self.registry.get("test_tool")

        result = self.engine.implement(
            self.project,
            self._selection(tool),
            tool_arguments={
                "test_tool": {
                    "value": 7,
                }
            },
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, "IMPLEMENTED")
        self.assertEqual(result.implemented_tools, ["test_tool"])
        self.assertEqual(result.results[0]["output"], 14)

    def test_missing_implementation_remains_pending(self):
        """A selected tool without an implementation must remain pending."""

        tool = self.registry.get("test_tool")

        result = self.engine.implement(
            self.project,
            self._selection(tool),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertEqual(result.pending_tools, ["test_tool"])
        self.assertEqual(result.implemented_tools, [])

    def test_approval_required_tool_remains_pending(self):
        """Approval-gated tools must not execute without approval."""

        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        called = []

        self.executor.register_implementation(
            "test_tool",
            lambda: called.append(True),
        )

        result = self.engine.implement(
            self.project,
            self._selection(tool),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertEqual(
            result.approval_required_tools,
            ["test_tool"],
        )
        self.assertEqual(called, [])

    def test_missing_capability_is_preserved_as_pending(self):
        """Missing capabilities must remain visible to the implementation stage."""

        result = self.engine.implement(
            self.project,
            ToolSelectionResult(
                required_capabilities=["testing", "missing_capability"],
                selected_tools=[],
                missing_capabilities=["missing_capability"],
            ),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertIn(
            "capability:missing_capability",
            result.pending_tools,
        )


    def test_execution_plan_drives_tool_execution(self):
        """An execution plan must drive tool execution with planned arguments."""
        from app.core.execution_plan import ExecutionPlan, ToolExecutionStep

        tool = self.registry.get("test_tool")

        self.executor.calls = []

        def planned_tool(value):
            self.executor.calls.append(
                {"kwargs": {"value": value}}
            )
            return value

        self.executor.register_implementation(
            "test_tool",
            planned_tool,
        )

        selection = self._selection(tool)

        execution_plan = ExecutionPlan(
            steps=[
                ToolExecutionStep(
                    tool_name="test_tool",
                    arguments={"value": "planned"},
                )
            ]
        )

        result = self.engine.implement(
            self.project,
            selection,
            execution_plan=execution_plan,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, "IMPLEMENTED")
        self.assertEqual(result.implemented_tools, ["test_tool"])
        self.assertEqual(
            self.executor.calls[-1]["kwargs"],
            {"value": "planned"},
        )


if __name__ == "__main__":
    unittest.main()
