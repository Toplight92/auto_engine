import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeApiWorkerEndToEndTests(unittest.TestCase):
    def test_api_submission_worker_execution_and_result_survive_restart(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            root.mkdir()
            database = Path(temporary) / "client.sqlite3"
            token = "client-api-token-with-at-least-thirty-two-random-characters"

            contract = compile_client_task_contract(
                project_id="api-worker-e2e-project",
                project_code="AE-2026-000797",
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
                project_id="api-worker-e2e-project",
                project_code="AE-2026-000797",
                client_name="API Worker E2E Client",
                required_capabilities=["workflow_engine"],
            )
            package = build_client_runtime_package(manifest, task_contract=contract)
            for filename, source in package["files"].items():
                (root / filename).write_text(source, encoding="utf-8")

            contract_path = root / "task-contract.json"
            contract_data = json.loads(contract_path.read_text(encoding="utf-8"))
            contract_data["execution_enabled"] = True
            contract_path.write_text(
                json.dumps(contract_data, sort_keys=True), encoding="utf-8"
            )
            approvals = {
                item["step_id"]: {
                    "approved_by": "Client Representative",
                    "approval_reference": "approval-" + item["step_id"],
                }
                for item in contract_data["task_definitions"]
                if item.get("requires_human_approval") is True
            }
            workflow_payload = {
                "step_payloads": {
                    "count-records": {"records": ["one", "two", "three"]}
                },
                "approvals": approvals,
            }

            previous_database = os.environ.get("CLIENT_DATABASE_PATH")
            previous_token = os.environ.get("CLIENT_API_TOKEN")
            os.environ["CLIENT_DATABASE_PATH"] = str(database)
            os.environ["CLIENT_API_TOKEN"] = token
            module_names = (
                "tasks", "workflow_runner", "authorization", "worker",
            )
            previous_modules = {name: sys.modules.pop(name, None) for name in module_names}
            sys.path.insert(0, str(root))
            server = None
            try:
                api_spec = importlib.util.spec_from_file_location(
                    "generated_client_api", root / "app.py"
                )
                api = importlib.util.module_from_spec(api_spec)
                api_spec.loader.exec_module(api)
                api.execution_authorized = lambda *args: True

                server = ThreadingHTTPServer(("127.0.0.1", 0), api.API)
                server_thread = threading.Thread(
                    target=server.serve_forever, daemon=True
                )
                server_thread.start()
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
                        return response.status, json.loads(response.read().decode("utf-8"))

                status, accepted = request_json(
                    "POST", "/workflows", workflow_payload
                )
                self.assertEqual(status, 202)
                job_id = accepted["job_id"]
                self.assertEqual(accepted["status"], "queued")

                def load_worker():
                    spec = importlib.util.spec_from_file_location(
                        "worker", root / "worker.py"
                    )
                    module = importlib.util.module_from_spec(spec)
                    sys.modules["worker"] = module
                    spec.loader.exec_module(module)
                    module.execution_authorized = lambda *args: True
                    return module

                worker = load_worker()
                worker.initialize()
                self.assertTrue(worker.run_once())

                status, completed = request_json("GET", "/jobs/" + str(job_id))
                self.assertEqual(status, 200)
                self.assertEqual(completed["status"], "completed")
                self.assertEqual(completed["attempt_count"], 1)
                self.assertEqual(completed["result"]["workflow_status"], "completed")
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

                status, after_restart = request_json(
                    "GET", "/jobs/" + str(job_id)
                )
                self.assertEqual(status, 200)
                self.assertEqual(after_restart, completed)
            finally:
                if server is not None:
                    server.shutdown()
                    server.server_close()
                sys.path.remove(str(root))
                for name in module_names:
                    sys.modules.pop(name, None)
                    if previous_modules[name] is not None:
                        sys.modules[name] = previous_modules[name]
                if previous_database is None:
                    os.environ.pop("CLIENT_DATABASE_PATH", None)
                else:
                    os.environ["CLIENT_DATABASE_PATH"] = previous_database
                if previous_token is None:
                    os.environ.pop("CLIENT_API_TOKEN", None)
                else:
                    os.environ["CLIENT_API_TOKEN"] = previous_token


if __name__ == "__main__":
    unittest.main()
