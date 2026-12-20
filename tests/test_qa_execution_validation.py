"""Independent validation tests for workflow execution evidence."""

import unittest
from types import SimpleNamespace

from app.agents.qa_engineer import QAEngineerAgent


class QAExecutionValidationTests(unittest.TestCase):
    def setUp(self):
        self.agent = QAEngineerAgent()
        self.step_name = "Execute local_task 1"
        self.workflow = SimpleNamespace(
            steps=[SimpleNamespace(name=self.step_name, tool_name="local_task")],
            unmapped_tools=[],
        )

    def implementation(self, *, dry_run=False, completed=True, verified=True):
        output = {
            "success": completed,
            "status": "COMPLETED" if completed else "PENDING",
            "dry_run": dry_run,
            "completed_steps": [self.step_name] if completed and not dry_run else [],
            "pending_steps": [],
            "failed_step": None,
            "step_results": [{
                "step": self.step_name,
                "status": "completed" if completed and not dry_run else "ready",
                "verified": verified if completed and not dry_run else False,
            }],
        }
        return SimpleNamespace(
            success=completed and not dry_run,
            results=[{"tool_name": "workflow_engine", "output": output}],
        )

    def test_passes_only_for_completed_verified_non_dry_run(self):
        result = self.agent.validate_execution(
            self.workflow,
            self.implementation(),
        )
        self.assertTrue(result.passed)
        self.assertEqual(result.status, "PASSED")
        self.assertEqual(result.verified_steps, [self.step_name])

    def test_dry_run_is_not_accepted_as_execution(self):
        result = self.agent.validate_execution(
            self.workflow,
            self.implementation(dry_run=True),
        )
        self.assertFalse(result.passed)
        self.assertTrue(any("dry run" in item.lower() for item in result.failures))

    def test_unverified_step_is_rejected(self):
        result = self.agent.validate_execution(
            self.workflow,
            self.implementation(verified=False),
        )
        self.assertFalse(result.passed)
        self.assertEqual(result.verified_steps, [])

    def test_workflow_without_mapped_actions_is_not_qa_passed(self):
        workflow = SimpleNamespace(steps=[], unmapped_tools=[])
        result = self.agent.validate_execution(workflow, self.implementation())
        self.assertFalse(result.passed)
        self.assertTrue(any("no explicitly mapped" in item.lower() for item in result.failures))

    def test_unmapped_capabilities_block_validation(self):
        workflow = SimpleNamespace(
            steps=[SimpleNamespace(name=self.step_name, tool_name="local_task")],
            unmapped_tools=["capability:missing"],
        )
        result = self.agent.validate_execution(workflow, self.implementation())
        self.assertFalse(result.passed)
        self.assertTrue(any("unmapped" in item.lower() for item in result.failures))


if __name__ == "__main__":
    unittest.main()
