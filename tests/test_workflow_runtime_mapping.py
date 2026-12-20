import unittest
from types import SimpleNamespace

from app.agents.workflow_engineer import WorkflowEngineerAgent
from app.core.client_task_contract import compile_client_task_contract
from app.core.models import ClientRequest
from app.core.state import EngineState


class WorkflowRuntimeMappingTests(unittest.TestCase):
    def test_workflow_engineer_explicitly_maps_input_validation(self):
        agent = WorkflowEngineerAgent(state=EngineState())
        request = ClientRequest(
            raw_request="Create a customer onboarding workflow.",
            client_name="Example Client",
        )
        architecture = SimpleNamespace(
            workflow_steps=["Receive new customer", "Create customer profile"],
            human_approval_points=[],
        )

        workflow = agent.design(request, architecture)

        validation = next(
            step for step in workflow.steps if step.name == "Validate Input"
        )
        self.assertEqual(validation.runtime_task, "validate_required_fields")
        trigger = next(
            step for step in workflow.steps if step.step_type == "trigger"
        )
        self.assertIsNone(trigger.runtime_task)

    def test_trigger_is_structural_and_does_not_block_contract_or_become_dependency(self):
        workflow = {
            "steps": [
                {
                    "id": "trigger",
                    "name": "Receive Trigger",
                    "step_type": "trigger",
                },
                {
                    "id": "validate",
                    "name": "Validate Input",
                    "step_type": "validation",
                    "runtime_task": "validate_required_fields",
                    "depends_on": ["trigger"],
                },
            ]
        }
        contract = compile_client_task_contract(
            project_id="project-1",
            project_code="AE-2026-000001",
            workflow=workflow,
            approved=True,
        )

        self.assertEqual(contract["contract_status"], "ready")
        self.assertEqual(contract["unmapped_workflow_steps"], [])
        self.assertEqual(
            contract["task_definitions"][0]["depends_on"],
            [],
        )
        self.assertEqual(
            contract["task_definitions"][0]["task_name"],
            "validate_required_fields",
        )

    def test_unmapped_action_still_blocks_contract(self):
        workflow = {
            "steps": [
                {
                    "id": "trigger",
                    "step_type": "trigger",
                },
                {
                    "id": "validate",
                    "step_type": "validation",
                    "runtime_task": "validate_required_fields",
                    "depends_on": ["trigger"],
                },
                {
                    "id": "send-email",
                    "name": "Send email",
                    "tool_name": "email_sender",
                    "action": "Send an email",
                    "depends_on": ["validate"],
                },
            ]
        }
        contract = compile_client_task_contract(
            project_id="project-2",
            project_code="AE-2026-000002",
            workflow=workflow,
            approved=True,
        )
        self.assertEqual(contract["contract_status"], "incomplete")
        self.assertEqual(contract["unmapped_workflow_steps"], ["send-email"])


if __name__ == "__main__":
    unittest.main()
