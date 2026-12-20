import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_task_contract import RUNTIME_TASK_SCHEMAS
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeIntegrationAdapterTests(unittest.TestCase):
    def _manifest(self, integrations):
        return build_client_runtime_manifest(
            project_id="hubspot-client",
            client_name="HubSpot Client",
            project_code="AE-2026-000789",
            required_capabilities=["workflow_engine"],
            integrations=integrations,
            workflow_trigger="manual",
        )

    def _contract(self, manifest):
        return {
            "schema_version": "1.0",
            "project_id": manifest["project_id"],
            "project_code": manifest["project_code"],
            "workflow_approved": True,
            "contract_status": "ready",
            "task_definitions": [{
                "step_id": "crm_step",
                "name": "Create CRM contact",
                "task_name": "hubspot_crm",
                "payload_schema": RUNTIME_TASK_SCHEMAS["hubspot_crm"],
                "depends_on": [],
                "requires_human_approval": True,
                "on_error": "Stop and notify the custodian.",
            }],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }

    def test_explicit_hubspot_integration_generates_client_owned_adapter(self):
        manifest = self._manifest([{"system": "HubSpot"}])
        package = build_client_runtime_package(
            manifest, task_contract=self._contract(manifest)
        )
        self.assertIn("integrations.py", package["files"])
        self.assertIn("hubspot_crm", package["files"]["tasks.py"])
        self.assertIn("CLIENT_HUBSPOT_ACCESS_TOKEN", package["files"][".env.example"])
        self.assertNotIn("AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN", "".join(package["files"].values()))
        self.assertIn("https://api.hubapi.com", package["files"]["integrations.py"])
        for filename, source in package["files"].items():
            if filename.endswith(".py"):
                compile(source, filename, "exec")

    def test_hubspot_task_requires_explicit_manifest_integration(self):
        manifest = self._manifest([])
        with self.assertRaisesRegex(ValueError, "explicit HubSpot integration"):
            build_client_runtime_package(
                manifest, task_contract=self._contract(manifest)
            )
        package = build_client_runtime_package(manifest)
        self.assertNotIn("integrations.py", package["files"])

    def test_prepare_operation_is_local_and_provider_calls_are_fixed_host(self):
        manifest = self._manifest([{"system": "HubSpot"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "integrations.py").write_text(
                package["files"]["integrations.py"], encoding="utf-8"
            )
            (root / "tasks.py").write_text(package["files"]["tasks.py"], encoding="utf-8")
            sys.path.insert(0, str(root))
            previous = os.environ.get("CLIENT_HUBSPOT_ACCESS_TOKEN")
            os.environ["CLIENT_HUBSPOT_ACCESS_TOKEN"] = "client-private-token"
            try:
                spec = importlib.util.spec_from_file_location(
                    "generated_hubspot_integration", root / "integrations.py"
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                prepared = module.execute_hubspot_crm(operation="prepare")
                self.assertTrue(prepared["success"])
                self.assertFalse(prepared["provider_contacted"])
                task_spec = importlib.util.spec_from_file_location(
                    "generated_hubspot_tasks", root / "tasks.py"
                )
                task_module = importlib.util.module_from_spec(task_spec)
                task_spec.loader.exec_module(task_module)
                dispatched = task_module.handle("hubspot_crm", {"operation": "prepare"})
                self.assertTrue(dispatched["success"])

                response = MagicMock()
                response.status = 200
                response.read.return_value = b'{"results":[]}'
                response.__enter__.return_value = response
                with patch.object(module._OPENER, "open", return_value=response) as request:
                    result = module.execute_hubspot_crm(operation="test_connection")
                self.assertTrue(result["success"])
                self.assertEqual(result["status"], "verified")
                self.assertNotIn("client-private-token", json.dumps(result))
                request_args = request.call_args.args
                self.assertTrue(request_args[0].full_url.startswith("https://api.hubapi.com/"))
                self.assertEqual(request_args[0].get_header("Authorization"), "Bearer client-private-token")
            finally:
                sys.path.remove(str(root))
                if previous is None:
                    os.environ.pop("CLIENT_HUBSPOT_ACCESS_TOKEN", None)
                else:
                    os.environ["CLIENT_HUBSPOT_ACCESS_TOKEN"] = previous

    def test_generated_contract_schema_rejects_boolean_as_integer(self):
        manifest = self._manifest([{"system": "HubSpot"}])
        package = build_client_runtime_package(manifest)
        scope = {"__name__": "generated_client_app_test", "__file__": "app.py"}
        previous_token = os.environ.get("CLIENT_API_TOKEN")
        os.environ["CLIENT_API_TOKEN"] = "test-client-runtime-token"
        try:
            exec(compile(package["files"]["app.py"], "app.py", "exec"), scope)
            schema = {"type": "integer"}
            self.assertTrue(scope["schema_matches"](5, schema))
            self.assertFalse(scope["schema_matches"](True, schema))
        finally:
            if previous_token is None:
                os.environ.pop("CLIENT_API_TOKEN", None)
            else:
                os.environ["CLIENT_API_TOKEN"] = previous_token


if __name__ == "__main__":
    unittest.main()
