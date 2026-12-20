import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import (
    build_client_runtime_package,
    write_client_runtime_package,
)
from app.memory.project_memory import ProjectMemory
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeSignedAuthorizationE2ETests(unittest.TestCase):
    def test_signed_authorization_api_worker_and_restart_work_as_one_client_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            database = Path(temporary) / "client.sqlite3"
            token = "client-api-token-with-at-least-thirty-two-random-characters"
            key = "client-controlled-execution-key-0123456789abcdef"
            validation_reference = "DEPLOY-AE-2026-000798-20261220T080000Z"

            contract = compile_client_task_contract(
                project_id="signed-auth-e2e-project",
                project_code="AE-2026-000798",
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
                project_id="signed-auth-e2e-project",
                project_code="AE-2026-000798",
                client_name="Signed Authorization E2E Client",
                required_capabilities=["workflow_engine"],
            )
            package = build_client_runtime_package(manifest, task_contract=contract)
            memory = ProjectMemory(base_dir=Path(temporary) / "store")
            write_client_runtime_package(
                package,
                root,
                write_coordinator=memory.write_coordinator,
            )

            validation = {
                "schema_version": "1.0",
                "project_id": "signed-auth-e2e-project",
                "project_code": "AE-2026-000798",
                "validation_reference": validation_reference,
                "status": "DEPLOYMENT_VALIDATED",
                "verified": True,
                "auto_engine_disconnected": {"operator_confirmed": True},
                "checks": [
                    {"name": name, "passed": True, "detail": "local integration test"}
                    for name in (
                        "project_identity",
                        "client_api_secret",
                        "compose_configuration",
                        "runtime_services",
                        "api_health",
                        "api_authentication",
                    )
                ],
                "validated_at": "2026-12-20T08:00:00+00:00",
            }
            (root / "deployment-validation.json").write_text(
                json.dumps(validation, sort_keys=True), encoding="utf-8"
            )
            (root / ".env").write_text(
                "CLIENT_API_TOKEN=" + token + "\n"
                + "CLIENT_EXECUTION_AUTHORIZATION_KEY=" + key + "\n",
                encoding="utf-8",
            )

            auth_env = dict(os.environ)
            auth_env.pop("CLIENT_API_TOKEN", None)
            auth_env.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
            authorized = subprocess.run(
                [
                    sys.executable,
                    "authorize_execution.py",
                    "--approved-by", "Client Representative",
                    "--approval-reference", "client-approval-798",
                    "--deployment-validation-reference", validation_reference,
                ],
                cwd=root,
                env=auth_env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(authorized.returncode, 0, authorized.stderr)
            authorization = json.loads(
                (root / "execution-authorization.json").read_text(encoding="utf-8")
            )
            self.assertTrue(authorization["execution_enabled"])
            self.assertEqual(authorization["project_code"], "AE-2026-000798")

            deployment_spec = importlib.util.spec_from_file_location(
                "generated_client_deployment_runner",
                root / "deploy_client_runtime.py",
            )
            deployment = importlib.util.module_from_spec(deployment_spec)
            deployment_spec.loader.exec_module(deployment)
            runtime_manifest = json.loads(
                (root / "manifest.json").read_text(encoding="utf-8")
            )
            deployment._verify_execution_authorization(
                root,
                runtime_manifest,
                {"CLIENT_EXECUTION_AUTHORIZATION_KEY": key},
            )
            self.assertFalse((root / "__pycache__").exists())

            previous_database = os.environ.get("CLIENT_DATABASE_PATH")
            previous_token = os.environ.get("CLIENT_API_TOKEN")
            previous_key = os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY")
            os.environ["CLIENT_DATABASE_PATH"] = str(database)
            os.environ["CLIENT_API_TOKEN"] = token
            os.environ["CLIENT_EXECUTION_AUTHORIZATION_KEY"] = key
            module_names = ("tasks", "workflow_runner", "authorization", "worker")
            previous_modules = {
                name: sys.modules.pop(name, None) for name in module_names
            }
            sys.path.insert(0, str(root))
            server = None
            try:
                api_spec = importlib.util.spec_from_file_location(
                    "generated_signed_client_api", root / "app.py"
                )
                api = importlib.util.module_from_spec(api_spec)
                api_spec.loader.exec_module(api)
                self.assertTrue(api.execution_authorized(
                    root / "task-contract.json",
                    root / "execution-authorization.json",
                    json.loads((root / "task-contract.json").read_text(encoding="utf-8")),
                    key,
                ))

                server = ThreadingHTTPServer(("127.0.0.1", 0), api.API)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                base_url = "http://127.0.0.1:" + str(server.server_address[1])

                def request_json(method, path, body=None):
                    data = None if body is None else json.dumps(body).encode("utf-8")
                    request = Request(
                        base_url + path,
                        data=data,
                        method=method,
                        headers={
                            "Authorization": "Bearer " + token,
                            "Content-Type": "application/json",
                        },
                    )
                    with urlopen(request, timeout=5) as response:
                        return response.status, json.loads(
                            response.read().decode("utf-8")
                        )

                contract_data = json.loads(
                    (root / "task-contract.json").read_text(encoding="utf-8")
                )
                approvals = {
                    item["step_id"]: {
                        "approved_by": "Client Representative",
                        "approval_reference": "approval-" + item["step_id"],
                    }
                    for item in contract_data["task_definitions"]
                    if item.get("requires_human_approval") is True
                }
                status, accepted = request_json(
                    "POST",
                    "/workflows",
                    {
                        "step_payloads": {
                            "count-records": {"records": ["one", "two", "three"]}
                        },
                        "approvals": approvals,
                    },
                )
                self.assertEqual(status, 202)

                def load_worker():
                    spec = importlib.util.spec_from_file_location(
                        "worker", root / "worker.py"
                    )
                    module = importlib.util.module_from_spec(spec)
                    sys.modules["worker"] = module
                    spec.loader.exec_module(module)
                    return module

                worker = load_worker()
                worker.initialize()
                self.assertTrue(worker.run_once())

                status, completed = request_json(
                    "GET", "/jobs/" + str(accepted["job_id"])
                )
                self.assertEqual(status, 200)
                self.assertEqual(completed["status"], "completed")
                self.assertEqual(completed["attempt_count"], 1)
                self.assertEqual(
                    completed["result"]["step_results"]["count-records"],
                    {"count": 3},
                )
                self.assertIsNone(completed["error"])

                for name in module_names:
                    sys.modules.pop(name, None)
                restarted_worker = load_worker()
                restarted_worker.initialize()
                self.assertFalse(restarted_worker.run_once())
                status, persisted = request_json(
                    "GET", "/jobs/" + str(accepted["job_id"])
                )
                self.assertEqual(status, 200)
                self.assertEqual(persisted, completed)

                workflow_input = Path(temporary) / "independent-workflow-input.json"
                workflow_input.write_text(
                    json.dumps({
                        "step_payloads": {
                            "count-records": {"records": ["alpha", "beta", "gamma"]}
                        },
                        "approvals": {},
                    }),
                    encoding="utf-8",
                )
                evidence_path = Path(temporary) / "independent-operation-evidence.json"
                operation_spec = importlib.util.spec_from_file_location(
                    "generated_independent_operation_validator",
                    root / "verify_independent_operation.py",
                )
                operation = importlib.util.module_from_spec(operation_spec)
                operation_spec.loader.exec_module(operation)

                worker_holder = [restarted_worker]
                worker_stop = threading.Event()

                def process_client_jobs():
                    while not worker_stop.is_set():
                        worker_holder[0].run_once()
                        worker_stop.wait(0.05)

                worker_thread = threading.Thread(
                    target=process_client_jobs, daemon=True
                )
                worker_thread.start()

                def restart_client_services(command, **kwargs):
                    nonlocal server
                    self.assertEqual(command, ["docker", "compose", "restart"])
                    old_server = server
                    host, port = old_server.server_address
                    old_server.shutdown()
                    old_server.server_close()
                    server = ThreadingHTTPServer((host, port), api.API)
                    threading.Thread(
                        target=server.serve_forever, daemon=True
                    ).start()
                    for name in module_names:
                        sys.modules.pop(name, None)
                    worker_holder[0] = load_worker()
                    worker_holder[0].initialize()
                    return subprocess.CompletedProcess(command, 0, "restarted", "")

                try:
                    with patch.object(sys, "argv", [
                        "verify_independent_operation.py",
                        "--base-url", base_url,
                        "--confirm-auto-engine-disconnected",
                        "--restart-services",
                        "--workflow-input", str(workflow_input),
                        "--timeout-seconds", "5",
                        "--evidence", str(evidence_path),
                    ]), patch.object(
                        operation.subprocess,
                        "run",
                        side_effect=restart_client_services,
                    ):
                        with self.assertRaises(SystemExit) as verified:
                            operation.main()
                    self.assertEqual(verified.exception.code, 0)
                finally:
                    worker_stop.set()
                    worker_thread.join(timeout=2)

                independence = json.loads(
                    evidence_path.read_text(encoding="utf-8")
                )
                self.assertEqual(
                    independence["status"], "INDEPENDENT_OPERATION_VERIFIED"
                )
                self.assertTrue(independence["verified"])
                self.assertEqual(
                    independence["project_code"], "AE-2026-000798"
                )
                self.assertTrue(all(
                    check["passed"] for check in independence["checks"]
                ))
            finally:
                if server is not None:
                    server.shutdown()
                    server.server_close()
                sys.path.remove(str(root))
                for name in module_names:
                    sys.modules.pop(name, None)
                    if previous_modules[name] is not None:
                        sys.modules[name] = previous_modules[name]
                for name, previous in (
                    ("CLIENT_DATABASE_PATH", previous_database),
                    ("CLIENT_API_TOKEN", previous_token),
                    ("CLIENT_EXECUTION_AUTHORIZATION_KEY", previous_key),
                ):
                    if previous is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = previous


if __name__ == "__main__":
    unittest.main()
