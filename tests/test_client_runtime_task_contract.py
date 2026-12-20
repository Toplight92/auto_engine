import json
import unittest

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeTaskContractTests(unittest.TestCase):
    def setUp(self):
        self.project_id = "client-42"
        self.project_code = "AE-2026-000042"
        self.manifest = build_client_runtime_manifest(
            project_id=self.project_id,
            project_code=self.project_code,
            client_name="Example Client",
            required_capabilities=["workflow_engine"],
        )
        self.workflow = {
            "steps": [
                {
                    "step_id": "count-orders",
                    "name": "Count orders",
                    "runtime_task": "count_records",
                }
            ]
        }
        self.contract = compile_client_task_contract(
            project_id=self.project_id,
            project_code=self.project_code,
            workflow=self.workflow,
            approved=True,
        )

    def test_manifest_preserves_permanent_project_code(self):
        self.assertEqual(self.manifest["project_code"], self.project_code)
        with self.assertRaises(ValueError):
            build_client_runtime_manifest(
                project_id=self.project_id,
                project_code="not-a-project-code",
                client_name="Example Client",
            )

    def test_package_embeds_contract_and_restricts_generated_handlers(self):
        package = build_client_runtime_package(
            self.manifest, task_contract=self.contract
        )
        self.assertIn("task-contract.json", package["files"])
        embedded = json.loads(package["files"]["task-contract.json"])
        self.assertEqual(embedded["project_id"], self.project_id)
        self.assertEqual(embedded["project_code"], self.project_code)
        self.assertEqual(embedded["contract_status"], "ready")
        self.assertFalse(embedded["execution_enabled"])
        self.assertEqual(
            embedded["task_definitions"][0]["task_name"], "count_records"
        )
        self.assertIn("count_records", package["files"]["tasks.py"])
        self.assertIn("task-contract.json", package["files"]["worker.py"])
        self.assertIn("execution is disabled", package["files"]["worker.py"])
        self.assertIn("CONTRACT_REQUIRED=True", package["files"]["worker.py"])
        self.assertIn("execution_authorized(CONTRACT,AUTHORIZATION,contract,EXECUTION_KEY)", package["files"]["worker.py"])
        self.assertNotIn("EXECUTION_AUTHORIZED=False", package["files"]["worker.py"])
        self.assertFalse(package["production_ready"])
        self.assertFalse(package["task_contract_execution_enabled"])

        scope = {}
        exec(compile(package["files"]["tasks.py"], "tasks.py", "exec"), scope)
        self.assertEqual(
            scope["handle"]("count_records", {"records": [1, 2]}),
            {"count": 2},
        )
        with self.assertRaises(ValueError):
            scope["handle"]("map_fields", {"record": {}, "mapping": {}})

    def test_rejects_project_identity_mismatch(self):
        bad = dict(self.contract, project_code="AE-2026-999999")
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad)

    def test_rejects_incomplete_contract(self):
        bad = dict(self.contract, contract_status="incomplete")
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad)

    def test_rejects_unapproved_or_execution_enabled_contract(self):
        bad_approval = dict(self.contract, workflow_approved=False)
        with self.assertRaises(PermissionError):
            build_client_runtime_package(self.manifest, task_contract=bad_approval)
        enabled = dict(self.contract, execution_enabled=True)
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=enabled)

    def test_rejects_unmapped_steps(self):
        bad = dict(self.contract, unmapped_workflow_steps=["send-email"])
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad)

    def test_rejects_tampered_payload_schema_and_unknown_tasks(self):
        bad_schema = json.loads(json.dumps(self.contract))
        bad_schema["task_definitions"][0]["payload_schema"] = {"type": "string"}
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad_schema)
        bad_task = json.loads(json.dumps(self.contract))
        bad_task["task_definitions"][0]["task_name"] = "execute_shell"
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad_task)

    def test_rejects_invalid_dependency_order(self):
        bad = json.loads(json.dumps(self.contract))
        bad["task_definitions"][0]["depends_on"] = ["later-step"]
        with self.assertRaises(ValueError):
            build_client_runtime_package(self.manifest, task_contract=bad)

    def test_legacy_package_without_contract_remains_supported(self):
        package = build_client_runtime_package(
            build_client_runtime_manifest(
                project_id=self.project_id,
                client_name="Example Client",
            )
        )
        self.assertNotIn("task-contract.json", package["files"])
        self.assertIsNone(package["task_contract_status"])


if __name__ == "__main__":
    unittest.main()
