import unittest
from types import SimpleNamespace

from app.core.client_task_contract import compile_client_task_contract
from app.agents.workflow_engineer import WorkflowStep, WorkflowDefinition


class ClientTaskContractTests(unittest.TestCase):
    def setUp(self):
        self.identity = {
            "project_id": "internal-project-42",
            "project_code": "AE-2026-000042",
        }

    def test_compiles_only_explicitly_mapped_approved_steps(self):
        workflow = WorkflowDefinition(
            name="Customer data workflow",
            trigger="New customer record",
            steps=[
                WorkflowStep(
                    name="Validate customer",
                    action="Validate incoming customer data",
                    step_type="validation",
                    runtime_task="validate_required_fields",
                ),
                WorkflowStep(
                    name="Count customer records",
                    action="Count accepted customer records",
                    runtime_task="count_records",
                    depends_on=["Validate customer"],
                    requires_human_approval=True,
                ),
                WorkflowStep(
                    name="Send customer notification",
                    action="Send an email to the customer",
                    tool_name="email_sender",
                ),
            ],
        )
        contract = compile_client_task_contract(
            **self.identity, workflow=workflow, approved=True
        )
        self.assertEqual(contract["contract_status"], "incomplete")
        self.assertTrue(contract["workflow_approved"])
        self.assertFalse(contract["execution_enabled"])
        self.assertEqual(contract["project_code"], self.identity["project_code"])
        self.assertEqual(
            [item["task_name"] for item in contract["task_definitions"]],
            ["validate_required_fields", "count_records"],
        )
        self.assertEqual(
            contract["task_definitions"][1]["depends_on"],
            ["Validate customer"],
        )
        self.assertTrue(contract["task_definitions"][1]["requires_human_approval"])
        self.assertEqual(
            contract["unmapped_workflow_steps"],
            ["Send customer notification"],
        )
        self.assertIn(
            "required_fields",
            contract["task_definitions"][0]["payload_schema"]["required"],
        )

    def test_all_steps_mapped_produces_ready_contract(self):
        workflow = {
            "steps": [
                {"id": "one", "name": "Count", "runtime_task": "count_records"},
                {
                    "id": "two",
                    "name": "Format",
                    "runtime_task": "render_template",
                    "depends_on": ["one"],
                },
            ]
        }
        result = compile_client_task_contract(
            **self.identity, workflow=workflow, approved=True
        )
        self.assertEqual(result["contract_status"], "ready")
        self.assertEqual(result["unmapped_workflow_steps"], [])

    def test_requires_explicit_approval(self):
        with self.assertRaises(PermissionError):
            compile_client_task_contract(
                **self.identity, workflow={"steps": []}, approved=False
            )

    def test_rejects_invalid_project_code(self):
        with self.assertRaises(ValueError):
            compile_client_task_contract(
                project_id="p1",
                project_code="sha256:abc",
                workflow={"steps": []},
                approved=True,
            )

    def test_rejects_unsupported_runtime_task_instead_of_guessing(self):
        workflow = {"steps": [{"id": "step-1", "runtime_task": "send_email"}]}
        with self.assertRaises(ValueError):
            compile_client_task_contract(
                **self.identity, workflow=workflow, approved=True
            )

    def test_rejects_duplicate_ids_and_forward_dependencies(self):
        duplicate = {
            "steps": [
                {"id": "same", "runtime_task": "count_records"},
                {"id": "same", "runtime_task": "count_records"},
            ]
        }
        with self.assertRaises(ValueError):
            compile_client_task_contract(
                **self.identity, workflow=duplicate, approved=True
            )

        forward = {
            "steps": [
                {
                    "id": "first",
                    "runtime_task": "count_records",
                    "depends_on": ["later"],
                },
                {"id": "later", "runtime_task": "count_records"},
            ]
        }
        with self.assertRaises(ValueError):
            compile_client_task_contract(
                **self.identity, workflow=forward, approved=True
            )


if __name__ == "__main__":
    unittest.main()
