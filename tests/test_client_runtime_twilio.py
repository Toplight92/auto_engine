import base64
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


class ClientRuntimeTwilioAdapterTests(unittest.TestCase):
    def _manifest(self, integrations):
        return build_client_runtime_manifest(
            project_id="twilio-client",
            client_name="Twilio Client",
            project_code="AE-2026-000790",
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
                "step_id": "send_message",
                "name": "Send approved customer message",
                "task_name": "twilio_messaging",
                "payload_schema": RUNTIME_TASK_SCHEMAS["twilio_messaging"],
                "depends_on": [],
                "requires_human_approval": True,
                "on_error": "Stop and notify the custodian.",
            }],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }

    def test_twilio_adapter_is_included_only_for_explicit_integration(self):
        manifest = self._manifest([{"system": "Twilio"}])
        package = build_client_runtime_package(
            manifest, task_contract=self._contract(manifest)
        )
        self.assertIn("twilio_adapter.py", package["files"])
        self.assertIn("twilio_messaging", package["files"]["tasks.py"])
        self.assertIn("CLIENT_TWILIO_AUTH_TOKEN", package["files"][".env.example"])
        self.assertIn("https://api.twilio.com/2010-04-01", package["files"]["twilio_adapter.py"])
        self.assertNotIn("AUTO_ENGINE_TWILIO", "".join(package["files"].values()))
        for filename, source in package["files"].items():
            if filename.endswith(".py"):
                compile(source, filename, "exec")

    def test_twilio_task_requires_explicit_manifest_integration(self):
        manifest = self._manifest([])
        with self.assertRaisesRegex(ValueError, "explicit Twilio integration"):
            build_client_runtime_package(
                manifest, task_contract=self._contract(manifest)
            )
        package = build_client_runtime_package(manifest)
        self.assertNotIn("twilio_adapter.py", package["files"])

    def test_prepare_is_local_and_send_uses_client_credentials_and_fixed_endpoint(self):
        manifest = self._manifest([{"system": "Twilio"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "twilio_adapter.py").write_text(
                package["files"]["twilio_adapter.py"], encoding="utf-8"
            )
            (root / "tasks.py").write_text(package["files"]["tasks.py"], encoding="utf-8")
            sys.path.insert(0, str(root))
            keys = {
                "CLIENT_TWILIO_ACCOUNT_SID": "AC" + "a" * 32,
                "CLIENT_TWILIO_AUTH_TOKEN": "client-twilio-secret",
                "CLIENT_TWILIO_FROM": "+15551234567",
            }
            previous = {key: os.environ.get(key) for key in keys}
            os.environ.update(keys)
            try:
                spec = importlib.util.spec_from_file_location(
                    "generated_twilio_adapter", root / "twilio_adapter.py"
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                prepared = module.execute_twilio_messaging(
                    operation="prepare", channel="sms", message="Hello"
                )
                self.assertTrue(prepared["success"])
                self.assertFalse(prepared["provider_contacted"])

                task_spec = importlib.util.spec_from_file_location(
                    "generated_twilio_tasks", root / "tasks.py"
                )
                task_module = importlib.util.module_from_spec(task_spec)
                task_spec.loader.exec_module(task_module)
                dispatched = task_module.handle(
                    "twilio_messaging",
                    {"operation": "prepare", "channel": "sms", "message": "Hello"},
                )
                self.assertTrue(dispatched["success"])

                response = MagicMock()
                response.status = 201
                response.read.return_value = json.dumps({
                    "sid": "SM" + "b" * 32, "status": "queued"
                }).encode()
                response.__enter__.return_value = response
                with patch.object(module._OPENER, "open", return_value=response) as request:
                    result = module.execute_twilio_messaging(
                        operation="send", channel="sms",
                        recipient="+15557654321", message="Approved update",
                    )
                self.assertTrue(result["success"])
                self.assertEqual(result["status"], "accepted")
                self.assertEqual(result["provider_status"], "queued")
                self.assertEqual(result["message_sid"], "SM" + "b" * 32)
                self.assertNotIn("client-twilio-secret", json.dumps(result))
                req = request.call_args.args[0]
                self.assertTrue(req.full_url.startswith("https://api.twilio.com/2010-04-01/Accounts/"))
                expected = "Basic " + base64.b64encode(
                    (keys["CLIENT_TWILIO_ACCOUNT_SID"] + ":client-twilio-secret").encode()
                ).decode()
                self.assertEqual(req.get_header("Authorization"), expected)
                self.assertEqual(req.get_method(), "POST")
            finally:
                sys.path.remove(str(root))
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def test_invalid_recipient_and_inbound_receive_do_not_contact_provider(self):
        manifest = self._manifest([{"system": "Twilio"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "twilio_adapter.py"
            path.write_text(package["files"]["twilio_adapter.py"], encoding="utf-8")
            spec = importlib.util.spec_from_file_location("generated_twilio_invalid", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with patch.object(module._OPENER, "open") as request:
                invalid = module.execute_twilio_messaging(
                    operation="send", recipient="not-a-phone",
                    message="Hello", channel="sms",
                )
                inbound = module.execute_twilio_messaging(operation="receive")
            self.assertFalse(invalid["success"])
            self.assertEqual(invalid["status"], "invalid_input")
            self.assertEqual(inbound["status"], "unsupported")
            request.assert_not_called()

    def test_redirect_handler_does_not_forward_twilio_credentials(self):
        manifest = self._manifest([{"system": "Twilio"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "twilio_adapter.py"
            path.write_text(package["files"]["twilio_adapter.py"], encoding="utf-8")
            spec = importlib.util.spec_from_file_location("generated_twilio_redirect", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            handler = module._NoRedirectHandler()
            self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "https://attacker.example/"))

if __name__ == "__main__":
    unittest.main()
