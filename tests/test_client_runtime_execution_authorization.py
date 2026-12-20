import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import (
    build_client_runtime_package,
    verify_client_runtime_package,
    write_client_runtime_package,
)
from app.core.client_task_contract import compile_client_task_contract
from app.memory.project_memory import ProjectMemory


class ClientRuntimeExecutionAuthorizationTests(unittest.TestCase):
    def make_package(self):
        contract = compile_client_task_contract(
            project_id="authorization-project",
            project_code="AE-2026-000654",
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
            project_id="authorization-project",
            project_code="AE-2026-000654",
            client_name="Authorization Client",
        )
        return build_client_runtime_package(manifest, task_contract=contract)

    def write_validation_evidence(self, destination, reference):
        evidence = {
            "schema_version": "1.0",
            "project_id": "authorization-project",
            "project_code": "AE-2026-000654",
            "validation_reference": reference,
            "status": "DEPLOYMENT_VALIDATED",
            "verified": True,
            "auto_engine_disconnected": {"operator_confirmed": True},
            "checks": [
                {"name": name, "passed": True, "detail": "test"}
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
        (destination / "deployment-validation.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def test_client_cli_creates_signed_authorization_and_updates_package_manifest(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            destination = root_path / "runtime"
            write_client_runtime_package(
                self.make_package(),
                destination,
                write_coordinator=memory.write_coordinator,
            )
            key = "client-controlled-execution-key-0123456789abcdef"
            validation_reference = "DEPLOY-AE-2026-000654-20261220T080000Z"
            self.write_validation_evidence(destination, validation_reference)
            (destination / ".env").write_text(
                "CLIENT_EXECUTION_AUTHORIZATION_KEY=" + key + "\n",
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
            result = subprocess.run(
                [
                    sys.executable,
                    "authorize_execution.py",
                    "--approved-by",
                    "Client Representative",
                    "--approval-reference",
                    "signed-client-approval-654",
                    "--deployment-validation-reference",
                    validation_reference,
                ],
                cwd=destination,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            verification = verify_client_runtime_package(destination)
            self.assertEqual(verification["status"], "verified")
            self.assertTrue(verification["execution_authorization_present"])
            self.assertNotIn(".env", [item["filename"] for item in json.loads((destination / "manifest.json").read_text(encoding="utf-8"))["files"]])

            contract_path = destination / "task-contract.json"
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
            namespace = {"__name__": "client_authorization_test"}
            exec(
                compile(
                    (destination / "authorization.py").read_text(encoding="utf-8"),
                    "authorization.py",
                    "exec",
                ),
                namespace,
            )
            authorize = namespace["execution_authorized"]
            self.assertTrue(
                authorize(
                    contract_path,
                    destination / "execution-authorization.json",
                    contract,
                    key,
                )
            )
            self.assertFalse(
                authorize(
                    contract_path,
                    destination / "execution-authorization.json",
                    contract,
                    "wrong-key-that-is-long-enough-to-fail-validation",
                )
            )

            validation_path = destination / "deployment-validation.json"
            validation_path.write_text(
                validation_path.read_text(encoding="utf-8") + " ",
                encoding="utf-8",
            )
            self.assertFalse(
                authorize(
                    contract_path,
                    destination / "execution-authorization.json",
                    contract,
                    key,
                )
            )

            contract["project_code"] = "AE-2026-999999"
            self.assertFalse(
                authorize(
                    contract_path,
                    destination / "execution-authorization.json",
                    contract,
                    key,
                )
            )

    def test_contract_or_signature_tampering_invalidates_authorization(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            destination = root_path / "runtime"
            write_client_runtime_package(
                self.make_package(),
                destination,
                write_coordinator=memory.write_coordinator,
            )
            key = "client-controlled-execution-key-0123456789abcdef"
            validation_reference = "DEPLOY-AE-2026-000654-20261220T080001Z"
            self.write_validation_evidence(destination, validation_reference)
            (destination / ".env").write_text(
                "CLIENT_EXECUTION_AUTHORIZATION_KEY=" + key + "\n",
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
            subprocess.run(
                [
                    sys.executable,
                    "authorize_execution.py",
                    "--approved-by",
                    "Client Representative",
                    "--approval-reference",
                    "signed-client-approval-655",
                    "--deployment-validation-reference",
                    validation_reference,
                ],
                cwd=destination,
                env=env,
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
            contract_path = destination / "task-contract.json"
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
            namespace = {}
            exec(
                compile(
                    (destination / "authorization.py").read_text(encoding="utf-8"),
                    "authorization.py",
                    "exec",
                ),
                namespace,
            )
            auth_path = destination / "execution-authorization.json"
            authorization = json.loads(auth_path.read_text(encoding="utf-8"))
            authorization["signature"] = "0" * 64
            auth_path.write_text(json.dumps(authorization), encoding="utf-8")
            self.assertFalse(
                namespace["execution_authorized"](
                    contract_path, auth_path, contract, key
                )
            )


    def test_contract_worker_starts_idle_without_authorization_but_refuses_to_execute(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            package = self.make_package()
            for filename in ("worker.py", "tasks.py", "workflow_runner.py", "authorization.py", "task-contract.json"):
                (root_path / filename).write_text(package["files"][filename], encoding="utf-8")
            db_path = str(root_path / "client.sqlite3")
            previous_db = os.environ.get("CLIENT_DATABASE_PATH")
            previous_key = os.environ.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
            previous_path = list(sys.path)
            saved_modules = {
                name: sys.modules.pop(name)
                for name in ("tasks", "workflow_runner", "authorization")
                if name in sys.modules
            }
            sys.path.insert(0, str(root_path))
            try:
                os.environ["CLIENT_DATABASE_PATH"] = db_path
                spec = importlib.util.spec_from_file_location(
                    "generated_unauthorized_worker", root_path / "worker.py"
                )
                worker = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(worker)
                worker.initialize()
                with sqlite3.connect(db_path) as database:
                    database.execute(
                        "INSERT INTO jobs(task,payload) VALUES (?,?)",
                        (
                            "__workflow__",
                            json.dumps({
                                "step_payloads": {"count-records": {"records": [1]}},
                                "approvals": {},
                            }),
                        ),
                    )
                self.assertTrue(worker.run_once())
                with sqlite3.connect(db_path) as database:
                    status, error = database.execute(
                        "SELECT status,error_message FROM jobs WHERE id=1"
                    ).fetchone()
                self.assertEqual(status, "failed")
                self.assertIn("authorization is no longer valid", error)
            finally:
                sys.path[:] = previous_path
                for name in ("tasks", "workflow_runner", "authorization"):
                    sys.modules.pop(name, None)
                sys.modules.update(saved_modules)
                if previous_db is None:
                    os.environ.pop("CLIENT_DATABASE_PATH", None)
                else:
                    os.environ["CLIENT_DATABASE_PATH"] = previous_db
                if previous_key is not None:
                    os.environ["CLIENT_EXECUTION_AUTHORIZATION_KEY"] = previous_key

    def test_example_placeholder_key_cannot_authorize_execution(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            destination = root_path / "runtime"
            write_client_runtime_package(
                self.make_package(),
                destination,
                write_coordinator=memory.write_coordinator,
            )
            (destination / ".env").write_text(
                "CLIENT_EXECUTION_AUTHORIZATION_KEY=replace-with-at-least-32-random-characters\n",
                encoding="utf-8",
            )
            env = dict(os.environ)
            env.pop("CLIENT_EXECUTION_AUTHORIZATION_KEY", None)
            result = subprocess.run(
                [
                    sys.executable,
                    "authorize_execution.py",
                    "--approved-by",
                    "Client Representative",
                    "--approval-reference",
                    "approval-placeholder",
                    "--deployment-validation-reference",
                    "validation-placeholder",
                ],
                cwd=destination,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((destination / "execution-authorization.json").exists())

    def test_authorization_cli_and_verifier_sources_compile(self):
        package = self.make_package()
        for filename in ("authorization.py", "authorize_execution.py"):
            compile(package["files"][filename], filename, "exec")


if __name__ == "__main__":
    unittest.main()
