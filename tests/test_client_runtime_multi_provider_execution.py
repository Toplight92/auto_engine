import importlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import RUNTIME_TASK_SCHEMAS


class ClientRuntimeMultiProviderExecutionTests(unittest.TestCase):
    def test_all_provider_steps_execute_through_generated_workflow_runner(self):
        manifest = build_client_runtime_manifest(
            project_id="multi-provider-execution",
            project_code="AE-2026-000795",
            client_name="Multi Provider Execution Client",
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
                    "on_error": "Stop and escalate.",
                }
                for task_name in task_names
            ],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }
        package = build_client_runtime_package(manifest, task_contract=contract)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for filename, source in package["files"].items():
                (root / filename).write_text(source, encoding="utf-8")

            module_names = (
                "tasks", "workflow_runner", "integrations", "twilio_adapter",
                "postgres_adapter", "email_adapter",
            )
            previous_modules = {name: sys.modules.pop(name, None) for name in module_names}
            sys.path.insert(0, str(root))
            try:
                tasks = importlib.import_module("tasks")
                runner = importlib.import_module("workflow_runner")
                providers = {
                    "integrations": ("execute_hubspot_crm",),
                    "twilio_adapter": ("execute_twilio_messaging",),
                    "postgres_adapter": ("execute_postgres_database",),
                    "email_adapter": ("execute_client_email",),
                }
                loaded = {name: importlib.import_module(name) for name in providers}
                mocks = {}
                with patch.object(
                    loaded["integrations"], "execute_hubspot_crm",
                    return_value={"success": True, "provider_contacted": True},
                ) as hubspot, patch.object(
                    loaded["twilio_adapter"], "execute_twilio_messaging",
                    return_value={"success": True, "provider_contacted": True},
                ) as twilio, patch.object(
                    loaded["postgres_adapter"], "execute_postgres_database",
                    return_value={"success": True, "provider_contacted": True},
                ) as postgres, patch.object(
                    loaded["email_adapter"], "execute_client_email",
                    return_value={"success": True, "provider_contacted": True},
                ) as email:
                    mocks = {
                        "hubspot_crm": hubspot,
                        "twilio_messaging": twilio,
                        "postgres_database": postgres,
                        "email_message": email,
                    }
                    enabled_contract = dict(contract, execution_enabled=True)
                    payloads = {
                        "hubspot_crm": {"operation": "test_connection"},
                        "twilio_messaging": {
                            "operation": "test_connection", "channel": "sms",
                        },
                        "postgres_database": {"operation": "test_connection"},
                        "email_message": {"operation": "test_connection"},
                    }
                    approvals = {
                        step_id: {
                            "approved_by": "Client Representative",
                            "approval_reference": "client-approval-" + step_id,
                        }
                        for step_id in task_names
                    }

                    with self.assertRaises(PermissionError):
                        runner.execute_workflow(enabled_contract, payloads, {})

                    result = runner.execute_workflow(
                        enabled_contract, payloads, approvals
                    )
                    self.assertEqual(result["workflow_status"], "completed")
                    self.assertEqual(set(result["step_results"]), set(task_names))
                    for task_name, mocked_provider in mocks.items():
                        with self.subTest(provider=task_name):
                            mocked_provider.assert_called_once()
                            self.assertTrue(
                                result["step_results"][task_name]["provider_contacted"]
                            )
            finally:
                sys.path.remove(str(root))
                for name in module_names:
                    sys.modules.pop(name, None)
                    if previous_modules[name] is not None:
                        sys.modules[name] = previous_modules[name]


if __name__ == "__main__":
    unittest.main()
