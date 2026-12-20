import importlib.util
import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeApiContractTests(unittest.TestCase):
    def start_api(self, root, steps, enable_execution=False, include_authorization=True):
        project_id = "api-contract-project"
        project_code = "AE-2026-000123"
        workflow = {"steps": steps}
        contract = compile_client_task_contract(
            project_id=project_id,
            project_code=project_code,
            workflow=workflow,
            approved=True,
        )
        manifest = build_client_runtime_manifest(
            project_id=project_id,
            project_code=project_code,
            client_name="API Contract Client",
        )
        package = build_client_runtime_package(
            manifest,
            task_contract=contract,
        )
        app_path = Path(root) / "app.py"
        app_path.write_text(package["files"]["app.py"], encoding="utf-8")
        contract_file = json.loads(package["files"]["task-contract.json"])
        if enable_execution:
            contract_file["execution_enabled"] = True
        contract_path = Path(root) / "task-contract.json"
        contract_path.write_text(json.dumps(contract_file), encoding="utf-8")
        (Path(root) / "authorization.py").write_text(
            package["files"]["authorization.py"], encoding="utf-8"
        )

        self.previous_token = os.environ.get("CLIENT_API_TOKEN")
        self.previous_db = os.environ.get("CLIENT_DATABASE_PATH")
        self.previous_auth_key = os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY")
        self.previous_path = list(sys.path)
        self.root_path = str(Path(root))
        os.environ["CLIENT_API_TOKEN"] = "test-contract-api-token"
        os.environ["CLIENT_DATABASE_PATH"] = str(Path(root) / "client.sqlite3")
        auth_key = "test-client-execution-authorization-key-123456789"
        os.environ["CLIENT_EXECUTION_AUTHORIZATION_KEY"] = auth_key
        if enable_execution and include_authorization:
            contract_bytes = contract_path.read_bytes()
            authorization = {
                "schema_version": "1.0",
                "project_id": project_id,
                "project_code": project_code,
                "task_contract_sha256": hashlib.sha256(contract_bytes).hexdigest(),
                "authorized_by": "Client Representative",
                "approval_reference": "client-approval-api",
                "deployment_validation_reference": "deployment-test-api",
                "authorized_at": "2026-12-20T08:00:00+00:00",
            }
            canonical = json.dumps(
                authorization, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            authorization["signature"] = hmac.new(
                auth_key.encode("utf-8"), canonical, hashlib.sha256
            ).hexdigest()
            (Path(root) / "execution-authorization.json").write_text(
                json.dumps(authorization), encoding="utf-8"
            )
        sys.path.insert(0, str(Path(root)))
        spec = importlib.util.spec_from_file_location(
            "generated_contract_api_" + str(id(self)), app_path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        server = ThreadingHTTPServer(("127.0.0.1", 0), module.API)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.server = server
        self.thread = thread
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def stop_api(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()
        if self.previous_token is None:
            os.environ.pop("CLIENT_API_TOKEN", None)
        else:
            os.environ["CLIENT_API_TOKEN"] = self.previous_token
        if self.previous_db is None:
            os.environ.pop("CLIENT_DATABASE_PATH", None)
        else:
            os.environ["CLIENT_DATABASE_PATH"] = self.previous_db
        if self.previous_auth_key is None:
            os.environ.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
        else:
            os.environ["CLIENT_EXECUTION_AUTHORIZATION_KEY"] = self.previous_auth_key
        sys.path[:] = self.previous_path

    def post(self, path, body):
        request = Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": "Bearer test-contract-api-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def post_job(self, body):
        return self.post("/jobs", body)

    def post_workflow(self, body):
        return self.post("/workflows", body)

    def get_job(self, job_id):
        request = Request(
            self.base + f"/jobs/{job_id}",
            headers={"Authorization": "Bearer test-contract-api-token"},
            method="GET",
        )
        with urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read().decode("utf-8"))



    def test_execution_flag_without_client_signed_authorization_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.start_api(
                root,
                [
                    {
                        "step_id": "count-orders",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    }
                ],
                enable_execution=True,
                include_authorization=False,
            )
            try:
                status, body = self.post_workflow(
                    {
                        "step_payloads": {"count-orders": {"records": []}},
                    }
                )
                self.assertEqual(status, 403)
                self.assertEqual(body["error"], "execution_authorization_missing")
            finally:
                self.stop_api()

    def test_workflow_submission_requires_enabled_contract_and_approval_records(self):
        steps = [
            {
                "step_id": "count-orders",
                "runtime_task": "count_records",
                "depends_on": [],
            },
            {
                "step_id": "review-summary",
                "runtime_task": "render_template",
                "depends_on": ["count-orders"],
                "requires_human_approval": True,
            },
        ]
        with tempfile.TemporaryDirectory() as root:
            self.start_api(root, steps, enable_execution=False)
            try:
                status, body = self.post_workflow(
                    {
                        "step_payloads": {
                            "count-orders": {"records": [1, 2]},
                            "review-summary": {"template": "Reviewed", "values": {}},
                        },
                        "approvals": {
                            "review-summary": {
                                "approved_by": "Client Reviewer",
                                "approval_reference": "approval-api-1",
                            }
                        },
                    }
                )
                self.assertEqual(status, 403)
                self.assertEqual(body["error"], "task_execution_disabled")
            finally:
                self.stop_api()

        with tempfile.TemporaryDirectory() as root:
            self.start_api(root, steps, enable_execution=True)
            try:
                missing_approval_status, missing_approval_body = self.post_workflow(
                    {
                        "step_payloads": {
                            "count-orders": {"records": [1, 2]},
                            "review-summary": {"template": "Reviewed", "values": {}},
                        }
                    }
                )
                self.assertEqual(missing_approval_status, 400)
                self.assertEqual(missing_approval_body["error"], "invalid_workflow_approvals")

                invalid_payload_status, invalid_payload_body = self.post_workflow(
                    {
                        "step_payloads": {
                            "count-orders": {"records": "not-a-list"},
                            "review-summary": {"template": "Reviewed", "values": {}},
                        },
                        "approvals": {
                            "review-summary": {
                                "approved_by": "Client Reviewer",
                                "approval_reference": "approval-api-1",
                            }
                        },
                    }
                )
                self.assertEqual(invalid_payload_status, 400)
                self.assertEqual(invalid_payload_body["error"], "invalid_workflow_payload")

                status, body = self.post_workflow(
                    {
                        "step_payloads": {
                            "count-orders": {"records": [1, 2]},
                            "review-summary": {"template": "Reviewed", "values": {}},
                        },
                        "approvals": {
                            "review-summary": {
                                "approved_by": "Client Reviewer",
                                "approval_reference": "approval-api-1",
                            }
                        },
                    }
                )
                self.assertEqual(status, 202)
                self.assertTrue(body["workflow"])
                job_status, job = self.get_job(body["job_id"])
                self.assertEqual(job_status, 200)
                self.assertEqual(job["task_name"], "__workflow__")
                self.assertEqual(job["status"], "queued")
            finally:
                self.stop_api()

    def test_valid_contract_task_is_still_blocked_until_execution_authorization(self):
        with tempfile.TemporaryDirectory() as root:
            self.start_api(
                root,
                [
                    {
                        "step_id": "count-orders",
                        "name": "Count orders",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    }
                ],
            )
            try:
                status, body = self.post_job(
                    {
                        "step_id": "count-orders",
                        "task_name": "count_records",
                        "payload": {"records": [1, 2, 3]},
                    }
                )
                self.assertEqual(status, 403)
                self.assertEqual(body["error"], "task_execution_disabled")
                self.assertFalse((Path(root) / "client.sqlite3").exists())
            finally:
                self.stop_api()

    def test_api_rejects_payload_that_does_not_match_task_schema(self):
        with tempfile.TemporaryDirectory() as root:
            self.start_api(
                root,
                [
                    {
                        "step_id": "count-orders",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    }
                ],
            )
            try:
                status, body = self.post_job(
                    {
                        "step_id": "count-orders",
                        "task_name": "count_records",
                        "payload": {"records": "not-a-list"},
                    }
                )
                self.assertEqual(status, 400)
                self.assertEqual(body["error"], "invalid_task_payload")
            finally:
                self.stop_api()

    def test_api_rejects_unknown_step_and_task_mismatch(self):
        with tempfile.TemporaryDirectory() as root:
            self.start_api(
                root,
                [
                    {
                        "step_id": "count-orders",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    }
                ],
            )
            try:
                unknown_status, unknown_body = self.post_job(
                    {
                        "step_id": "unlisted-step",
                        "task_name": "count_records",
                        "payload": {"records": []},
                    }
                )
                self.assertEqual(unknown_status, 400)
                self.assertEqual(unknown_body["error"], "task_not_in_contract")

                mismatch_status, mismatch_body = self.post_job(
                    {
                        "step_id": "count-orders",
                        "task_name": "map_fields",
                        "payload": {"record": {}, "mapping": {}},
                    }
                )
                self.assertEqual(mismatch_status, 400)
                self.assertEqual(mismatch_body["error"], "task_not_in_contract")
            finally:
                self.stop_api()

    def test_api_requires_workflow_control_for_dependencies_or_human_approval(self):
        with tempfile.TemporaryDirectory() as root:
            self.start_api(
                root,
                [
                    {
                        "step_id": "count-orders",
                        "runtime_task": "count_records",
                        "depends_on": [],
                    },
                    {
                        "step_id": "map-orders",
                        "runtime_task": "map_fields",
                        "depends_on": ["count-orders"],
                    },
                    {
                        "step_id": "review-orders",
                        "runtime_task": "render_template",
                        "depends_on": [],
                        "requires_human_approval": True,
                    },
                ],
            )
            try:
                dependency_status, dependency_body = self.post_job(
                    {
                        "step_id": "map-orders",
                        "task_name": "map_fields",
                        "payload": {"record": {}, "mapping": {}},
                    }
                )
                approval_status, approval_body = self.post_job(
                    {
                        "step_id": "review-orders",
                        "task_name": "render_template",
                        "payload": {"template": "Hello", "values": {}},
                    }
                )
                self.assertEqual(dependency_status, 409)
                self.assertEqual(dependency_body["error"], "workflow_control_required")
                self.assertEqual(approval_status, 409)
                self.assertEqual(approval_body["error"], "workflow_control_required")
            finally:
                self.stop_api()


if __name__ == "__main__":
    unittest.main()
