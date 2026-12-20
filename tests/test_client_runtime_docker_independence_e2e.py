import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import (
    build_client_runtime_package,
    write_client_runtime_package,
)
from app.core.client_task_contract import compile_client_task_contract
from app.memory.project_memory import ProjectMemory


@unittest.skipUnless(shutil.which("docker"), "Docker CLI is unavailable on this runner")
class ClientRuntimeDockerIndependenceE2ETests(unittest.TestCase):
    def test_generated_runtime_deploys_authorizes_executes_and_survives_compose_restart(self):
        docker_info = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if docker_info.returncode != 0:
            self.skipTest("Docker daemon is unavailable on this runner")

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            runtime = base / "runtime"
            evidence = base / "independent-operation-evidence.json"
            workflow_input = base / "workflow-input.json"
            token = "docker-e2e-client-api-token-0123456789abcdef"
            key = "docker-e2e-client-execution-key-0123456789abcdef"
            project_id = "docker-independent-runtime-e2e"
            project_code = "AE-2026-000801"

            contract = compile_client_task_contract(
                project_id=project_id,
                project_code=project_code,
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
                project_id=project_id,
                project_code=project_code,
                client_name="Docker Independence E2E Client",
                required_capabilities=["workflow_engine"],
            )
            package = build_client_runtime_package(manifest, task_contract=contract)
            memory = ProjectMemory(base_dir=base / "project-memory")
            write_client_runtime_package(
                package,
                runtime,
                write_coordinator=memory.write_coordinator,
            )
            (runtime / ".env").write_text(
                "CLIENT_API_TOKEN=" + token + "\n"
                + "CLIENT_EXECUTION_AUTHORIZATION_KEY=" + key + "\n"
                + "CLIENT_DATABASE_PATH=/data/client.sqlite3\n",
                encoding="utf-8",
            )
            workflow_input.write_text(
                json.dumps({
                    "step_payloads": {
                        "count-records": {
                            "records": ["record-a", "record-b", "record-c"]
                        }
                    },
                    "approvals": {},
                }),
                encoding="utf-8",
            )

            def run(command, timeout=120):
                result = subprocess.run(
                    command,
                    cwd=runtime,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    "Command failed: "
                    + " ".join(command)
                    + "\nstdout:\n"
                    + result.stdout[-4000:]
                    + "\nstderr:\n"
                    + result.stderr[-4000:],
                )
                return result

            try:
                # Build and start a standalone client runtime. No Auto Engine
                # service or process is part of the generated Compose project.
                run(
                    [sys.executable, "deploy_client_runtime.py", "--deploy"],
                    timeout=600,
                )

                # Produce actual acceptance evidence from the running Compose
                # services, including an initial service restart and recovery.
                run(
                    [
                        sys.executable,
                        "validate_deployment.py",
                        "--confirm-auto-engine-disconnected",
                        "--restart-services",
                    ],
                    timeout=180,
                )
                validation = json.loads(
                    (runtime / "deployment-validation.json").read_text(
                        encoding="utf-8"
                    )
                )
                self.assertEqual(validation["status"], "DEPLOYMENT_VALIDATED")
                self.assertTrue(all(item["passed"] for item in validation["checks"]))
                validation_reference = validation["validation_reference"]
                self.assertTrue(validation_reference.startswith("DEPLOY-" + project_code + "-"))

                # Sign the project-bound deployment evidence and package digest.
                run(
                    [
                        sys.executable,
                        "authorize_execution.py",
                        "--approved-by",
                        "Client Representative",
                        "--approval-reference",
                        "docker-e2e-client-approval",
                        "--deployment-validation-reference",
                        validation_reference,
                    ],
                    timeout=30,
                )
                authorization = json.loads(
                    (runtime / "execution-authorization.json").read_text(
                        encoding="utf-8"
                    )
                )
                self.assertTrue(authorization["execution_enabled"])
                self.assertEqual(authorization["project_code"], project_code)

                # Deployment preflight re-verifies the signature before applying
                # the newly authorized contract to the running services.
                run(
                    [sys.executable, "deploy_client_runtime.py", "--deploy"],
                    timeout=600,
                )

                # The generated verifier submits a real workflow over HTTP,
                # waits for the worker result, restarts API + worker via Compose,
                # and verifies the same completed result remains available.
                run(
                    [
                        sys.executable,
                        "verify_independent_operation.py",
                        "--confirm-auto-engine-disconnected",
                        "--restart-services",
                        "--workflow-input",
                        str(workflow_input),
                        "--timeout-seconds",
                        "45",
                        "--evidence",
                        str(evidence),
                    ],
                    timeout=150,
                )
                result = json.loads(evidence.read_text(encoding="utf-8"))
                self.assertEqual(
                    result["status"], "INDEPENDENT_OPERATION_VERIFIED"
                )
                self.assertTrue(result["verified"])
                self.assertEqual(result["project_id"], project_id)
                self.assertEqual(result["project_code"], project_code)
                self.assertTrue(all(item["passed"] for item in result["checks"]))
                self.assertTrue(
                    (runtime / "execution-authorization.json").is_file()
                )
                self.assertFalse((runtime / "__pycache__").exists())
            finally:
                subprocess.run(
                    ["docker", "compose", "down", "--volumes", "--remove-orphans"],
                    cwd=runtime,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )


if __name__ == "__main__":
    unittest.main()
