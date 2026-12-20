"""Tests for controlled workflow execution."""

import unittest
from types import SimpleNamespace

from app.core.workflow_runner import WorkflowRunner
from app.tools.executor import ToolApproval, ToolExecutor
from app.tools.registry import ToolDefinition, ToolRegistry


class WorkflowRunnerTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.executor = ToolExecutor(registry=self.registry)
        self.registry.register(ToolDefinition(
            name="local_task",
            description="Test task",
            category="test",
            capabilities=["test"],
            metadata={"execution_status": "local_native", "production_ready": "true"},
        ))
        self.registry.register(ToolDefinition(
            name="approved_task",
            description="Approval task",
            category="test",
            capabilities=["approved"],
            requires_approval=True,
            metadata={"execution_status": "local_native", "production_ready": "true"},
        ))
        self.runner = WorkflowRunner(self.executor)

    def workflow(self, *steps):
        return SimpleNamespace(name="Test workflow", steps=list(steps))

    def step(self, name, tool_name, arguments=None, approval=False):
        return SimpleNamespace(
            name=name, tool_name=tool_name, arguments=arguments or {},
            requires_human_approval=approval,
        )

    def test_workflow_designer_binds_only_planned_tools_and_arguments(self):
        from app.agents.workflow_engineer import WorkflowDefinition, WorkflowEngineerAgent
        from app.core.execution_plan import ExecutionPlan, ToolExecutionStep
        workflow = WorkflowDefinition(name="test", trigger="start")
        plan = ExecutionPlan(steps=[
            ToolExecutionStep(tool_name="email", arguments={"subject": "hello"}, requires_approval=True),
            ToolExecutionStep(tool_name="workflow_engine", arguments={"workflow": "nested"}),
        ])
        mapped = WorkflowEngineerAgent().bind_execution_plan(workflow, plan)
        actions = [step for step in mapped.steps if step.step_type == "tool_action"]
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].tool_name, "email")
        self.assertEqual(actions[0].arguments["subject"], "hello")
        self.assertTrue(actions[0].requires_human_approval)

    def test_workflow_runner_blocks_unmapped_plan_before_side_effects(self):
        calls = []
        self.executor.register_implementation("local_task", lambda **kw: calls.append(True))
        workflow = self.workflow(self.step("one", "local_task"))
        workflow.unmapped_tools = ["capability:missing_provider"]
        result = self.runner.run(workflow, dry_run=False)
        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertEqual(calls, [])

    def test_dry_run_does_not_call_tool(self):
        calls = []
        self.executor.register_implementation("local_task", lambda **kw: calls.append(kw) or {"success": True})
        result = self.runner.run(self.workflow(self.step("one", "local_task")), dry_run=True)
        self.assertTrue(result.success)
        self.assertEqual(result.status, "DRY_RUN_READY")
        self.assertEqual(calls, [])

    def test_executes_registered_tool_and_verifies_success(self):
        self.executor.register_implementation("local_task", lambda value, **kw: {"success": True, "value": value})
        result = self.runner.run(
            self.workflow(self.step("one", "local_task", {"value": 7})),
            project_id="P-1", dry_run=False,
        )
        self.assertTrue(result.success)
        self.assertEqual(result.completed_steps, ["one"])
        self.assertTrue(result.step_results[0]["verified"])

    def test_approval_required_tool_does_not_run_without_approval(self):
        calls = []
        self.executor.register_implementation("approved_task", lambda **kw: calls.append(True) or {"success": True})
        result = self.runner.run(self.workflow(self.step("send", "approved_task")), dry_run=False)
        self.assertFalse(result.success)
        self.assertEqual(result.status, "PENDING")
        self.assertEqual(calls, [])

    def test_workflow_controller_executes_mapped_tool_end_to_end(self):
        from app.tools.implementations.foundational import execute_workflow_engine
        calls = []
        self.executor.register_implementation(
            "local_task",
            lambda value, **kw: calls.append(value) or {"success": True, "value": value},
        )
        workflow = self.workflow(self.step("prepare", "local_task", {"value": "client-data"}))
        result = execute_workflow_engine(
            _executor=self.executor,
            workflow=workflow,
            execution_context={"project_id": "project-42"},
            dry_run=False,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(calls, ["client-data"])
        self.assertEqual(result["completed_steps"], ["prepare"])

    def test_invalid_approval_object_is_rejected_safely(self):
        calls = []
        self.executor.register_implementation(
            "approved_task", lambda **kw: calls.append(True) or {"success": True},
        )
        result = self.runner.run(
            self.workflow(self.step("send", "approved_task")),
            approvals={"approved_task": {"status": "approved"}},
            dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.step_results[0]["status"], "approval_required")
        self.assertEqual(calls, [])

    def test_valid_approval_allows_approved_tool(self):
        self.executor.register_implementation("approved_task", lambda **kw: {"success": True})
        approval = ToolApproval(
            tool_name="approved_task", status="approved", approved_by="human",
        )
        result = self.runner.run(
            self.workflow(self.step("send", "approved_task")),
            approvals={"approved_task": approval}, dry_run=False,
        )
        self.assertTrue(result.success)

    def test_stops_after_failed_step(self):
        calls = []
        self.executor.register_implementation("local_task", lambda **kw: {"success": False})
        result = self.runner.run(self.workflow(
            self.step("first", "local_task"),
            self.step("second", "local_task"),
        ), dry_run=False)
        self.assertFalse(result.success)
        self.assertEqual(result.failed_step, "first")
        self.assertEqual(len(result.step_results), 1)

    def test_simulated_output_is_not_counted_as_verified(self):
        self.executor.register_implementation(
            "local_task",
            lambda **kw: {"status": "simulated", "execution_mode": "reference"},
        )
        result = self.runner.run(
            self.workflow(self.step("simulation", "local_task")),
            dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.failed_step, "simulation")

    def test_dependency_must_complete_before_dependent_action(self):
        self.executor.register_implementation("local_task", lambda **kw: {"success": True})
        result = self.runner.run(
            self.workflow(
                self.step("first", "local_task"),
                SimpleNamespace(
                    name="second", tool_name="local_task", arguments={},
                    requires_human_approval=False, depends_on=["uncompleted"],
                ),
            ),
            dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.step_results[1]["status"], "dependency_not_completed")

    def test_simulated_or_unready_tool_is_not_executed(self):
        self.registry.register(ToolDefinition(
            name="simulated_task", description="simulated", category="test",
            metadata={"execution_status": "simulated", "production_ready": "false"},
        ))
        calls = []
        self.executor.register_implementation("simulated_task", lambda **kw: calls.append(True))
        result = self.runner.run(
            self.workflow(self.step("fake", "simulated_task")), dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.step_results[0]["status"], "not_production_ready")
        self.assertEqual(calls, [])

    def test_nested_workflow_invocation_is_rejected(self):
        result = self.runner.run(
            self.workflow(self.step("nested", "workflow_engine")), dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(
            result.step_results[0]["status"], "nested_workflow_not_allowed",
        )

    def test_free_text_step_is_never_interpreted_as_an_action(self):
        result = self.runner.run(
            self.workflow(SimpleNamespace(name="instruction", action="run arbitrary code")),
            dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.status, "NO_EXECUTABLE_STEPS")

    def test_missing_tool_is_pending_not_fake_success(self):
        result = self.runner.run(
            self.workflow(self.step("missing", "not_registered")), dry_run=False,
        )
        self.assertFalse(result.success)
        self.assertEqual(result.step_results[0]["status"], "tool_unavailable")


if __name__ == "__main__":
    unittest.main()
