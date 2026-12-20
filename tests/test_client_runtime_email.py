import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_task_contract import RUNTIME_TASK_SCHEMAS
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeEmailAdapterTests(unittest.TestCase):
    def _manifest(self, integrations):
        return build_client_runtime_manifest(
            project_id="email-client",
            client_name="Email Client",
            project_code="AE-2026-000792",
            required_capabilities=["workflow_engine"],
            integrations=integrations,
            workflow_trigger="manual",
        )

    def _contract(self, manifest, approval=True):
        return {
            "schema_version": "1.0",
            "project_id": manifest["project_id"],
            "project_code": manifest["project_code"],
            "workflow_approved": True,
            "contract_status": "ready",
            "task_definitions": [{
                "step_id": "send_email",
                "name": "Send approved email",
                "task_name": "email_message",
                "payload_schema": RUNTIME_TASK_SCHEMAS["email_message"],
                "depends_on": [],
                "requires_human_approval": approval,
                "on_error": "Stop and notify the custodian.",
            }],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }

    def _load_adapter(self, root, package):
        path = root / "email_adapter.py"
        path.write_text(package["files"]["email_adapter.py"], encoding="utf-8")
        spec = importlib.util.spec_from_file_location("generated_email_adapter", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _smtp_environment(self):
        return {
            "CLIENT_SMTP_HOST": "smtp.example.test",
            "CLIENT_SMTP_PORT": "587",
            "CLIENT_SMTP_TIMEOUT": "15",
            "CLIENT_SMTP_USERNAME": "client-user",
            "CLIENT_SMTP_PASSWORD": "client-secret",
            "CLIENT_SMTP_FROM": "notifications@example.test",
            "CLIENT_SMTP_USE_SSL": "false",
            "CLIENT_SMTP_STARTTLS": "true",
        }

    def test_adapter_is_included_only_for_explicit_email_integration(self):
        manifest = self._manifest([{"system": "Email"}])
        package = build_client_runtime_package(
            manifest, task_contract=self._contract(manifest)
        )
        self.assertIn("email_adapter.py", package["files"])
        self.assertIn("email_message", package["files"]["tasks.py"])
        self.assertIn("CLIENT_SMTP_PASSWORD", package["files"][".env.example"])
        self.assertNotIn("AUTO_ENGINE_SMTP_PASSWORD", "".join(package["files"].values()))
        for filename, source in package["files"].items():
            if filename.endswith(".py"):
                compile(source, filename, "exec")

    def test_email_task_requires_explicit_integration_and_human_approval(self):
        manifest = self._manifest([])
        with self.assertRaisesRegex(ValueError, "explicit email integration"):
            build_client_runtime_package(
                manifest, task_contract=self._contract(manifest)
            )
        package = build_client_runtime_package(manifest)
        self.assertNotIn("email_adapter.py", package["files"])

        manifest = self._manifest([{"system": "Email"}])
        with self.assertRaisesRegex(ValueError, "explicit human approval"):
            build_client_runtime_package(
                manifest, task_contract=self._contract(manifest, approval=False)
            )

    def test_prepare_is_local_and_generated_task_dispatch_works(self):
        manifest = self._manifest([{"system": "Email"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = self._load_adapter(root, package)
            result = module.execute_client_email(
                operation="prepare", recipient="client@example.test",
                subject="Project update", body="The report is ready.",
            )
            self.assertTrue(result["success"])
            self.assertFalse(result["provider_contacted"])
            (root / "tasks.py").write_text(package["files"]["tasks.py"], encoding="utf-8")
            sys.path.insert(0, str(root))
            try:
                spec = importlib.util.spec_from_file_location(
                    "generated_email_tasks", root / "tasks.py"
                )
                tasks = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(tasks)
                dispatched = tasks.handle(
                    "email_message",
                    {"operation": "prepare", "subject": "Hello", "body": "World"},
                )
                self.assertTrue(dispatched["success"])
            finally:
                sys.path.remove(str(root))

    def test_send_uses_tls_configuration_and_never_returns_credentials(self):
        manifest = self._manifest([{"system": "Email"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            env = self._smtp_environment()
            previous = {key: os.environ.get(key) for key in env}
            os.environ.update(env)
            try:
                connection = MagicMock()
                connection.send_message.return_value = {}
                with patch.object(module, "_connect", return_value=connection) as connect:
                    result = module.execute_client_email(
                        operation="send", recipient="client@example.test",
                        subject="Approved notice", body="The delivery is ready.",
                    )
                self.assertTrue(result["success"])
                self.assertEqual(result["status"], "accepted_by_relay")
                self.assertTrue(result["provider_contacted"])
                self.assertNotIn("client-secret", str(result))
                connect.assert_called_once()
                message = connection.send_message.call_args.args[0]
                self.assertEqual(message["To"], "client@example.test")
                self.assertEqual(message["From"], "notifications@example.test")
                self.assertEqual(message["Subject"], "Approved notice")
                connection.quit.assert_called_once()
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def test_secure_transport_is_mandatory_and_invalid_headers_are_rejected(self):
        manifest = self._manifest([{"system": "Email"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            env = self._smtp_environment()
            env["CLIENT_SMTP_STARTTLS"] = "false"
            env["CLIENT_SMTP_USE_SSL"] = "false"
            previous = {key: os.environ.get(key) for key in env}
            os.environ.update(env)
            try:
                self.assertIsNone(module._settings())
                with patch.object(module, "_connect") as connect:
                    bad_email = module.execute_client_email(
                        operation="send", recipient="not-an-email",
                        subject="Hello", body="Body",
                    )
                    bad_subject = module.execute_client_email(
                        operation="send", recipient="client@example.test",
                        subject="Injected\r\nBcc: attacker@example.test", body="Body",
                    )
                self.assertEqual(bad_email["status"], "invalid_input")
                self.assertEqual(bad_subject["status"], "invalid_input")
                connect.assert_not_called()
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

    def test_receive_is_explicitly_unsupported(self):
        manifest = self._manifest([{"system": "Email"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            result = module.execute_client_email(operation="receive")
            self.assertEqual(result["status"], "unsupported")
            self.assertFalse(result["provider_contacted"])


if __name__ == "__main__":
    unittest.main()
