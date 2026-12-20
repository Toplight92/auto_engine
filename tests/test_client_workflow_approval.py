import tempfile
import unittest

from app.core.models import Project
from app.core.orchestrator import Orchestrator
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class FakeLLMReasoning:
    def analyze(self, **kwargs):
        return None


class ClientWorkflowApprovalTests(unittest.TestCase):
    def make_orchestrator(self, root):
        memory = ProjectMemory(base_dir=root)
        state = EngineState()
        return Orchestrator(
            state=state,
            project_memory=memory,
            llm_reasoning=FakeLLMReasoning(),
        ), memory

    def test_approval_compiles_and_persists_ready_contract(self):
        with tempfile.TemporaryDirectory() as root:
            orchestrator, memory = self.make_orchestrator(root)
            project = Project(
                project_id="approval-project-1",
                client_name="Example Client",
                title="Order counting workflow",
                workflow={
                    "trigger": "manual",
                    "steps": [
                        {
                            "step_id": "count-orders",
                            "name": "Count orders",
                            "runtime_task": "count_records",
                            "depends_on": [],
                        }
                    ],
                },
            )
            project.agent_outputs["classification"] = {
                "required_capabilities": ["workflow_engine"]
            }
            memory.save_project(project)

            result = orchestrator.approve_client_workflow(
                project.project_id,
                approved_by="Client Representative",
                approval_reference="client-approval-2026-001",
            )

            self.assertTrue(result.success)
            self.assertEqual(result.project_code, project.project_code)
            self.assertEqual(result.data["contract_status"], "ready")
            self.assertEqual(result.data["task_count"], 1)
            self.assertEqual(
                result.data["runtime_package_status"],
                "exported_scaffold_execution_disabled",
            )

            saved = memory.load_project_object(project.project_id)
            self.assertIsNotNone(saved)
            approval = saved.agent_outputs["client_workflow_approval"]
            contract = saved.agent_outputs["client_task_contract"]
            package = saved.agent_outputs["client_runtime_package"]
            self.assertEqual(approval["approval_reference"], "client-approval-2026-001")
            self.assertEqual(approval["project_code"], saved.project_code)
            self.assertEqual(len(approval["workflow_sha256"]), 64)
            self.assertEqual(contract["project_code"], saved.project_code)
            self.assertIn("task-contract.json", package["files"])
            self.assertFalse(package["task_contract_execution_enabled"])
            package_export = saved.agent_outputs["client_runtime_package_export"]
            self.assertEqual(package_export["status"], "exported")
            self.assertEqual(package_export["integrity_verification"]["status"], "verified")
            self.assertEqual(saved.approvals[-1]["type"], "client_workflow_approval")

    def test_incomplete_workflow_is_recorded_but_no_runtime_package_is_generated(self):
        with tempfile.TemporaryDirectory() as root:
            orchestrator, memory = self.make_orchestrator(root)
            project = Project(
                project_id="approval-project-2",
                workflow={
                    "steps": [
                        {
                            "step_id": "send-email",
                            "name": "Send email",
                            "action": "Send a client email",
                            "runtime_task": None,
                        }
                    ]
                },
            )
            memory.save_project(project)

            result = orchestrator.approve_client_workflow(
                project.project_id,
                approved_by="Client Representative",
                approval_reference="client-approval-2026-002",
            )

            self.assertTrue(result.success)
            self.assertEqual(result.data["contract_status"], "incomplete")
            self.assertEqual(
                result.data["runtime_package_status"],
                "blocked_incomplete_task_contract",
            )
            saved = memory.load_project_object(project.project_id)
            self.assertIsNone(saved.agent_outputs["client_runtime_package"])
            self.assertIsNone(saved.agent_outputs["client_runtime_package_export"])
            self.assertEqual(
                saved.agent_outputs["client_task_contract"]["unmapped_workflow_steps"],
                ["send-email"],
            )

    def test_empty_workflow_is_not_marked_ready(self):
        with tempfile.TemporaryDirectory() as root:
            orchestrator, memory = self.make_orchestrator(root)
            project = Project(
                project_id="approval-project-3",
                workflow={"steps": []},
            )
            memory.save_project(project)
            result = orchestrator.approve_client_workflow(
                project.project_id,
                approved_by="Client Representative",
                approval_reference="client-approval-2026-003",
            )
            self.assertEqual(result.data["contract_status"], "incomplete")
            self.assertEqual(
                result.data["unmapped_workflow_steps"],
                ["workflow_has_no_steps"],
            )

    def test_requires_approver_and_external_approval_reference(self):
        with tempfile.TemporaryDirectory() as root:
            orchestrator, memory = self.make_orchestrator(root)
            project = Project(
                project_id="approval-project-4",
                workflow={"steps": []},
            )
            memory.save_project(project)
            with self.assertRaises(ValueError):
                orchestrator.approve_client_workflow(
                    project.project_id,
                    approved_by=" ",
                    approval_reference="approval-1",
                )
            with self.assertRaises(ValueError):
                orchestrator.approve_client_workflow(
                    project.project_id,
                    approved_by="Client Representative",
                    approval_reference=" ",
                )

    def test_missing_project_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            orchestrator, _ = self.make_orchestrator(root)
            with self.assertRaises(ValueError):
                orchestrator.approve_client_workflow(
                    "missing-project",
                    approved_by="Client Representative",
                    approval_reference="approval-5",
                )


if __name__ == "__main__":
    unittest.main()
