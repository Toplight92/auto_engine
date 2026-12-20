import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class _HealthResponse:
    status = 200

    def read(self):
        return b'{"status":"healthy"}'

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ClientRuntimeDeploymentRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "runtime"
        self.root.mkdir()
        manifest = build_client_runtime_manifest(
            project_id="owned-host-deployment",
            project_code="AE-2026-000321",
            client_name="Owned Host Client",
        )
        package = build_client_runtime_package(manifest)
        for name, source in package["files"].items():
            (self.root / name).write_text(source, encoding="utf-8")
        self.manifest = {key: value for key, value in package.items() if key != "files"}
        (self.root / "manifest.json").write_text(
            json.dumps(self.manifest), encoding="utf-8"
        )
        self.token = "client-api-token-with-at-least-thirty-two-random-characters"
        (self.root / ".env").write_text(
            "CLIENT_API_TOKEN=" + self.token + "\n", encoding="utf-8"
        )
        script_path = self.root / "deploy_client_runtime.py"
        spec = importlib.util.spec_from_file_location(
            "generated_client_deployment_runner", script_path
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def tearDown(self):
        self.temp.cleanup()

    def test_preflight_does_not_start_services_without_deploy_flag(self):
        previous_cwd = os.getcwd()
        try:
            os.chdir(self.root)
            with patch.object(sys, "argv", ["deploy_client_runtime.py"]), patch.object(
                self.module.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    ["docker", "compose", "config", "--quiet"], 0, "", ""
                ),
            ) as run:
                with patch("builtins.print") as output:
                    self.module.main()
            run.assert_called_once_with(
                ["docker", "compose", "config", "--quiet"],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertIn("CONFIGURATION_READY", output.call_args.args[0])
        finally:
            os.chdir(previous_cwd)

    def test_deploy_flag_builds_services_and_waits_for_health(self):
        previous_cwd = os.getcwd()
        commands = []

        def fake_run(command, **kwargs):
            commands.append(command)
            if command == ["docker", "compose", "ps", "--services", "--filter", "status=running"]:
                return subprocess.CompletedProcess(command, 0, "api\nworker\nbackup\n", "")
            return subprocess.CompletedProcess(command, 0, "", "")

        try:
            os.chdir(self.root)
            with patch.object(sys, "argv", ["deploy_client_runtime.py", "--deploy"]), patch.object(
                self.module.subprocess, "run", side_effect=fake_run
            ), patch("urllib.request.urlopen", return_value=_HealthResponse()), patch(
                "builtins.print"
            ) as output:
                self.module.main()
            self.assertEqual(
                commands,
                [
                    ["docker", "compose", "config", "--quiet"],
                    ["docker", "compose", "up", "--build", "-d"],
                    ["docker", "compose", "ps", "--services", "--filter", "status=running"],
                ],
            )
            self.assertIn("DEPLOYED_HEALTHY", output.call_args.args[0])
        finally:
            os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()
