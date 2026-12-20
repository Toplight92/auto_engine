import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_task_contract import RUNTIME_TASK_SCHEMAS
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeMultiProviderValidationTests(unittest.TestCase):
    def test_all_four_provider_adapters_coexist_and_dispatch_local_prepare(self):
        manifest = build_client_runtime_manifest(
            project_id="multi-provider-client",
            client_name="Multi Provider Client",
            project_code="AE-2026-000793",
            required_capabilities=["workflow_engine"],
            integrations=[
                {"system": "HubSpot"},
                {"system": "Twilio"},
                {"system": "PostgreSQL"},
                {"system": "Email"},
            ],
            workflow_trigger="manual",
        )
        task_names = [
            "hubspot_crm",
            "twilio_messaging",
            "postgres_database",
            "email_message",
        ]
        contract = {
            "schema_version": "1.0",
            "project_id": manifest["project_id"],
            "project_code": manifest["project_code"],
            "workflow_approved": True,
            "contract_status": "ready",
            "task_definitions": [
                {
                    "step_id": task_name,
                    "name": task_name,
                    "task_name": task_name,
                    "payload_schema": RUNTIME_TASK_SCHEMAS[task_name],
                    "depends_on": [],
                    "requires_human_approval": True,
                    "on_error": "Stop and notify the custodian.",
                }
                for task_name in task_names
            ],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }
        package = build_client_runtime_package(manifest, task_contract=contract)
        expected_files = {
            "integrations.py",
            "twilio_adapter.py",
            "postgres_adapter.py",
            "email_adapter.py",
            "task-contract.json",
            "workflow_runner.py",
        }
        self.assertTrue(expected_files.issubset(package["files"]))
        self.assertIn("psycopg[binary]>=3.2,<4", package["files"]["requirements.txt"])
        self.assertIn("pip install --no-cache-dir -r requirements.txt", package["files"]["Dockerfile"])
        embedded = json.loads(package["files"]["task-contract.json"])
        self.assertEqual(
            [item["task_name"] for item in embedded["task_definitions"]],
            task_names,
        )
        self.assertTrue(all(item["requires_human_approval"] for item in embedded["task_definitions"]))
        self.assertFalse(package["production_ready"])
        self.assertFalse(package["auto_engine_runtime_dependency"])

        for filename, source in package["files"].items():
            if filename.endswith(".py"):
                compile(source, filename, "exec")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for filename, source in package["files"].items():
                (root / filename).write_text(source, encoding="utf-8")
            module_names = ("integrations", "twilio_adapter", "postgres_adapter", "email_adapter")
            previous_modules = {name: sys.modules.pop(name, None) for name in module_names}
            sys.path.insert(0, str(root))
            try:
                spec = importlib.util.spec_from_file_location(
                    "generated_multi_provider_tasks", root / "tasks.py"
                )
                tasks = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(tasks)

                cases = [
                    ("hubspot_crm", {"operation": "prepare"}),
                    ("twilio_messaging", {
                        "operation": "prepare", "channel": "sms", "message": "Hello",
                    }),
                    ("postgres_database", {"operation": "prepare"}),
                    ("email_message", {
                        "operation": "prepare", "subject": "Hello", "body": "World",
                    }),
                ]
                for task_name, payload in cases:
                    with self.subTest(task_name=task_name):
                        result = tasks.handle(task_name, payload)
                        self.assertTrue(result["success"])
                        self.assertFalse(result["provider_contacted"])
            finally:
                sys.path.remove(str(root))
                for name in module_names:
                    sys.modules.pop(name, None)
                    if previous_modules[name] is not None:
                        sys.modules[name] = previous_modules[name]

    def test_external_provider_tasks_cannot_be_packaged_without_human_approval(self):
        providers = [
            ("hubspot_crm", [{"system": "HubSpot"}]),
            ("twilio_messaging", [{"system": "Twilio"}]),
            ("postgres_database", [{"system": "PostgreSQL"}]),
            ("email_message", [{"system": "Email"}]),
        ]
        for task_name, integrations in providers:
            with self.subTest(task_name=task_name):
                manifest = build_client_runtime_manifest(
                    project_id="approval-" + task_name,
                    client_name="Approval Test",
                    project_code="AE-2026-000794",
                    required_capabilities=["workflow_engine"],
                    integrations=integrations,
                    workflow_trigger="manual",
                )
                contract = {
                    "schema_version": "1.0",
                    "project_id": manifest["project_id"],
                    "project_code": manifest["project_code"],
                    "workflow_approved": True,
                    "contract_status": "ready",
                    "task_definitions": [{
                        "step_id": "provider_step",
                        "name": "Provider action",
                        "task_name": task_name,
                        "payload_schema": RUNTIME_TASK_SCHEMAS[task_name],
                        "depends_on": [],
                        "requires_human_approval": False,
                        "on_error": "Stop.",
                    }],
                    "unmapped_workflow_steps": [],
                    "execution_enabled": False,
                }
                with self.assertRaisesRegex(ValueError, "explicit human approval"):
                    build_client_runtime_package(manifest, task_contract=contract)


if __name__ == "__main__":
    unittest.main()
