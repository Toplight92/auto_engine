import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class _Response:
    status = 202

    def __init__(self, body, status=202):
        self.status = status
        self.body = json.dumps(body).encode("utf-8")

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ClientRuntimeIndependentOperationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "runtime"
        self.root.mkdir()
        self.outside = Path(self.temp.name) / "evidence.json"
        self.input_path = Path(self.temp.name) / "workflow-input.json"
        contract = compile_client_task_contract(
            project_id="independent-operation-project",
            project_code="AE-2026-000789",
            workflow={
                "steps": [
                    {
                        "step_id": "count-records",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    }
                ]
            },
            approved=True,
        )
        manifest = build_client_runtime_manifest(
            project_id="independent-operation-project",
            project_code="AE-2026-000789",
            client_name="Independent Operation Client",
        )
        package = build_client_runtime_package(manifest, task_contract=contract)
        for filename, source in package["files"].items():
            (self.root / filename).write_text(source, encoding="utf-8")
        package_manifest = {key: value for key, value in package.items() if key != "files"}
        package_manifest["task_contract_execution_enabled"] = True
        (self.root / "manifest.json").write_text(
            json.dumps(package_manifest), encoding="utf-8"
        )
        task_contract = json.loads((self.root / "task-contract.json").read_text(encoding="utf-8"))
        task_contract["execution_enabled"] = True
        (self.root / "task-contract.json").write_text(
            json.dumps(task_contract), encoding="utf-8"
        )
        self.input_path.write_text(
            json.dumps({"step_payloads": {"count-records": {"records": [1, 2, 3]}}}),
            encoding="utf-8",
        )
        self.token = "client-api-token-with-at-least-thirty-two-random-characters"
        (self.root / ".env").write_text(
            "CLIENT_API_TOKEN=" + self.token + "\n", encoding="utf-8"
        )
        script_path = self.root / "verify_independent_operation.py"
        spec = importlib.util.spec_from_file_location(
            "generated_independent_operation_validator", script_path
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def tearDown(self):
        self.temp.cleanup()

    def test_independence_test_requires_operator_disconnect_and_restart(self):
        for args in (
            ["verify_independent_operation.py", "--restart-services", "--evidence", str(self.outside)],
            ["verify_independent_operation.py", "--confirm-auto-engine-disconnected", "--evidence", str(self.outside)],
        ):
            with patch.object(sys, "argv", args):
                with self.assertRaises(SystemExit) as stopped:
                    self.module.main()
                self.assertNotEqual(stopped.exception.code, 0)
        self.assertFalse(self.outside.exists())

    def test_workflow_result_is_verified_after_client_runtime_restart(self):
        previous_cwd = os.getcwd()
        previous_token = os.environ.pop("CLIENT_API_TOKEN", None)
        calls = []

        def fake_urlopen(request, timeout=10):
            calls.append((request.get_method(), request.full_url))
            if request.get_method() == "POST" and request.full_url.endswith("/workflows"):
                submitted = json.loads(request.data.decode("utf-8"))
                self.assertEqual(
                    submitted["step_payloads"],
                    {"count-records": {"records": [1, 2, 3]}},
                )
                return _Response({"job_id": 7, "status": "queued"})
            if request.get_method() == "GET" and request.full_url.endswith("/jobs/7"):
                return _Response({
                    "job_id": 7,
                    "task_name": "__workflow__",
                    "status": "completed",
                    "result": {
                        "workflow_status": "completed",
                        "step_results": {"count-records": {"count": 3}},
                    },
                    "error": None,
                }, status=200)
            raise AssertionError("Unexpected request: " + request.full_url)

        def fake_run(command, **kwargs):
            self.assertEqual(command, ["docker", "compose", "restart"])
            return subprocess.CompletedProcess(command, 0, "restarted", "")

        try:
            os.chdir(self.root)
            with patch.object(sys, "argv", [
                "verify_independent_operation.py",
                "--confirm-auto-engine-disconnected",
                "--restart-services",
                "--workflow-input", str(self.input_path),
                "--evidence", str(self.outside),
            ]), patch.object(self.module.subprocess, "run", side_effect=fake_run), patch(
                "urllib.request.urlopen", side_effect=fake_urlopen
            ):
                with self.assertRaises(SystemExit) as completed:
                    self.module.main()
            self.assertEqual(completed.exception.code, 0)
        finally:
            os.chdir(previous_cwd)
            if previous_token is not None:
                os.environ["CLIENT_API_TOKEN"] = previous_token

        evidence = json.loads(self.outside.read_text(encoding="utf-8"))
        self.assertEqual(evidence["status"], "INDEPENDENT_OPERATION_VERIFIED")
        self.assertTrue(evidence["verified"])
        self.assertEqual(evidence["project_code"], "AE-2026-000789")
        self.assertTrue(all(item["passed"] for item in evidence["checks"]))
        self.assertEqual(
            [call[0] for call in calls],
            ["POST", "GET", "GET"],
        )
        self.assertFalse((self.root / "independent-operation-evidence.json").exists())


if __name__ == "__main__":
    unittest.main()
