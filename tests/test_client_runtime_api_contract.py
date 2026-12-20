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
        root_path = Path(root)
        for filename, file_content in package["files"].items():
            (root_path / filename).write_text(file_content, encoding="utf-8")

        contract_file = json.loads((root_path / "task-contract.json").read_text(encoding="utf-8"))
        if enable_execution:
            contract_file["execution_enabled"] = True
        contract_path = root_path / "task-contract.json"
        contract_path.write_text(
            json.dumps(contract_file, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        package_manifest = {
            key: value for key, value in package.items() if key != "files"
        }
        file_entries = []
        for filename in package["files"]:
            data = (root_path / filename).read_bytes()
            file_entries.append(
                {
                    "filename": filename,
                    "size_bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        entries = {item["filename"]: item for item in file_entries}
        if enable_execution and include_authorization:
            validation_reference = "DEPLOY-AE-2026-000123-20261220T080000Z"
            validation = {
                "schema_version": "1.0",
                "project_id": project_id,
                "project_code": project_code,
                "validation_reference": validation_reference,
                "status": "DEPLOYMENT_VALIDATED",
                "verified": True,
                "auto_engine_disconnected": {"operator_confirmed": True},
                "checks": [
                    {"name": name, "passed": True, "detail": "test"}
                    for name in (
                        "project_identity", "client_api_secret",
                        "compose_configuration", "runtime_services",
                        "api_health", "api_authentication",
                    )
                ],
                "validated_at": "2026-12-20T08:00:00+00:00",
            }
            validation_path = root_path / "deployment-validation.json"
            validation_path.write_text(
                json.dumps(validation, ensure_ascii=False, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            validation_bytes = validation_path.read_bytes()
            entries["deployment-validation.json"] = {
                "filename": "deployment-validation.json",
                "size_bytes": len(validation_bytes),
                "sha256": hashlib.sha256(validation_bytes).hexdigest(),
            }
            hashed = sorted(
                [
                    {"filename": item["filename"], "sha256": item["sha256"]}
                    for item in entries.values()
                ],
                key=lambda item: item["filename"],
            )
            runtime_package_sha256 = hashlib.sha256(
                json.dumps(hashed, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            contract_bytes = contract_path.read_bytes()
            auth_key = "test-client-execution-authorization-key-123456789"
            authorization = {
                "schema_version": "1.0",
                "project_id": project_id,
                "project_code": project_code,
                "task_contract_sha256": hashlib.sha256(contract_bytes).hexdigest(),
                "runtime_package_sha256": runtime_package_sha256,
                "deployment_validation_sha256": hashlib.sha256(validation_bytes).hexdigest(),
                "execution_enabled": True,
                "authorized_by": "Client Representative",
                "approval_reference": "client-approval-api",
                "deployment_validation_reference": validation_reference,
                "authorized_at": "2026-12-20T08:00:00+00:00",
            }
            canonical = json.dumps(
                authorization, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            authorization["signature"] = hmac.new(
                auth_key.encode("utf-8"), canonical, hashlib.sha256
            ).hexdigest()
            authorization_path = root_path / "execution-authorization.json"
            authorization_path.write_text(
                json.dumps(authorization, ensure_ascii=False, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            auth_bytes = authorization_path.read_bytes()
            entries["execution-authorization.json"] = {
                "filename": "execution-authorization.json",
                "size_bytes": len(auth_bytes),
                "sha256": hashlib.sha256(auth_bytes).hexdigest(),
            }
            package_manifest["task_contract_execution_enabled"] = True
        package_manifest["files"] = sorted(
            entries.values(), key=lambda item: item["filename"]
        )
        (root_path / "manifest.json").write_text(
            json.dumps(package_manifest, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        self.previous_token = os.environ.get("CLIENT_API_TOKEN")
        self.previous_db = os.environ.get("CLIENT_DATABASE_PATH")
        self.previous_auth_key = os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY")
        self.previous_path = list(sys.path)
        self.previous_dont_write_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        self.root_path = str(root_path)
        os.environ["CLIENT_API_TOKEN"] = "test-contract-api-token"
        os.environ["CLIENT_DATABASE_PATH"] = str(root_path / "client.sqlite3")
        os.environ["CLIENT_EXECUTION_AUTHORIZATION_KEY"] = (
            "test-client-execution-authorization-key-123456789"
        )
        sys.path.insert(0, str(root_path))
        spec = importlib.util.spec_from_file_location(
            "generated_contract_api_" + str(id(self)), root_path / "app.py"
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
        sys.dont_write_bytecode = self.previous_dont_write_bytecode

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

    def test_contract_packages_require_complete_workflow_submission(self):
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
                self.assertEqual(status, 409)
                self.assertEqual(body["error"], "workflow_submission_required")
                self.assertFalse((Path(root) / "client.sqlite3").exists())
            finally:
                self.stop_api()

    def test_api_rejects_workflow_payload_that_does_not_match_task_schema(self):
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
            )
            try:
                status, body = self.post_workflow(
                    {
                        "step_payloads": {"count-orders": {"records": "not-a-list"}},
                    }
                )
                self.assertEqual(status, 400)
                self.assertEqual(body["error"], "invalid_workflow_payload")
            finally:
                self.stop_api()

    def test_api_rejects_unknown_or_extra_workflow_step_payloads(self):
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
            )
            try:
                unknown_status, unknown_body = self.post_workflow(
                    {"step_payloads": {"unlisted-step": {"records": []}}}
                )
                self.assertEqual(unknown_status, 400)
                self.assertEqual(unknown_body["error"], "invalid_workflow_payloads")

                extra_status, extra_body = self.post_workflow(
                    {
                        "step_payloads": {
                            "count-orders": {"records": []},
                            "extra-step": {},
                        }
                    }
                )
                self.assertEqual(extra_status, 400)
                self.assertEqual(extra_body["error"], "invalid_workflow_payloads")
            finally:
                self.stop_api()

    def test_api_routes_dependency_and_approval_steps_through_workflow_runner(self):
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
                status, body = self.post_job(
                    {
                        "step_id": "map-orders",
                        "task_name": "map_fields",
                        "payload": {"record": {}, "mapping": {}},
                    }
                )
                self.assertEqual(status, 409)
                self.assertEqual(body["error"], "workflow_submission_required")
            finally:
                self.stop_api()


if __name__ == "__main__":
    unittest.main()
