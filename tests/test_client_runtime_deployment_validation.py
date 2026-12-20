import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from io import BytesIO

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class _Response:
    def __init__(self, status, body):
        self.status = status
        self._body = json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ClientRuntimeDeploymentValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        manifest = build_client_runtime_manifest(
            project_id="deployment-check-project",
            project_code="AE-2026-000987",
            client_name="Deployment Check Client",
        )
        package = build_client_runtime_package(manifest)
        for name, source in package["files"].items():
            (self.root / name).write_text(source, encoding="utf-8")
        (self.root / "manifest.json").write_text(
            json.dumps({key: value for key, value in package.items() if key != "files"}),
            encoding="utf-8",
        )
        self.script_path = self.root / "validate_deployment.py"
        spec = importlib.util.spec_from_file_location(
            "generated_deployment_validator", self.script_path
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def tearDown(self):
        self.temp.cleanup()

    def test_acceptance_requires_explicit_auto_engine_disconnection_confirmation(self):
        with patch.object(sys, "argv", ["validate_deployment.py"]), patch.object(
            self.module.subprocess, "run"
        ) as run:
            with self.assertRaises(SystemExit) as stopped:
                self.module.main()
        self.assertNotEqual(stopped.exception.code, 0)
        run.assert_not_called()
        self.assertFalse((self.root / "deployment-validation.json").exists())

    def test_acceptance_checks_services_health_auth_and_restart_recovery(self):
        token = "client-api-token-with-at-least-thirty-two-random-characters"
        (self.root / ".env").write_text("CLIENT_API_TOKEN=" + token + "\n", encoding="utf-8")
        env_before = os.getcwd()
        previous_token = os.environ.get("CLIENT_API_TOKEN")
        os.environ.pop("CLIENT_API_TOKEN", None)

        def fake_run(command, **kwargs):
            if command[:4] == ["docker", "compose", "config", "--quiet"]:
                return subprocess.CompletedProcess(command, 0, "", "")
            if command[:4] == ["docker", "compose", "ps", "--services"]:
                return subprocess.CompletedProcess(command, 0, "api\nworker\n", "")
            if command[:3] == ["docker", "compose", "restart"]:
                return subprocess.CompletedProcess(command, 0, "restarted", "")
            raise AssertionError("Unexpected command: " + repr(command))

        def fake_urlopen(request, timeout=5):
            if request.full_url.endswith("/health"):
                return _Response(200, {"status": "healthy"})
            if request.full_url.endswith("/jobs/2147483647"):
                auth = request.headers.get("Authorization")
                if auth == "Bearer " + token:
                    raise HTTPError(request.full_url, 404, "missing", {}, BytesIO(b'{"error":"job_not_found"}'))
                raise HTTPError(request.full_url, 401, "unauthorized", {}, BytesIO(b'{"error":"unauthorized"}'))
            raise AssertionError("Unexpected URL: " + request.full_url)

        try:
            with patch.object(sys, "argv", [
                "validate_deployment.py",
                "--confirm-auto-engine-disconnected",
                "--restart-services",
            ]), patch.object(self.module.subprocess, "run", side_effect=fake_run), patch(
                "urllib.request.urlopen", side_effect=fake_urlopen
            ), patch("os.chdir", side_effect=lambda path: None):
                with patch.object(Path, "resolve", autospec=True, side_effect=lambda path: path):
                    # Execute from the generated package directory without changing process cwd.
                    self.module.__file__ = str(self.script_path)
                    with patch("pathlib.Path.resolve", autospec=True, side_effect=lambda path: path):
                        with patch("pathlib.Path.read_text", autospec=True, side_effect=lambda path, *a, **k: Path(str(path)).read_text(*a, **k)):
                            with patch("pathlib.Path.write_text", autospec=True, side_effect=lambda path, *a, **k: Path(str(path)).write_text(*a, **k)):
                                with patch("pathlib.Path.is_file", autospec=True, side_effect=lambda path: Path(str(path)).is_file()):
                                    with patch("pathlib.Path.is_symlink", autospec=True, side_effect=lambda path: False):
                                        with patch("pathlib.Path.is_dir", autospec=True, side_effect=lambda path: True):
                                            with patch("pathlib.Path.exists", autospec=True, side_effect=lambda path: Path(str(path)).exists()):
                                                with patch("pathlib.Path.iterdir", autospec=True, side_effect=lambda path: Path(str(path)).iterdir()):
                                                    # Run in a subprocess-like working directory context.
                                                    original_cwd = os.getcwd
                                                    os.getcwd = lambda: str(self.root)
                                                    try:
                                                        self.module.main()
                                                    finally:
                                                        os.getcwd = original_cwd
        finally:
            if previous_token is not None:
                os.environ["CLIENT_API_TOKEN"] = previous_token

        evidence = json.loads((self.root / "deployment-validation.json").read_text(encoding="utf-8"))
        self.assertEqual(evidence["status"], "DEPLOYMENT_VALIDATED")
        self.assertTrue(evidence["auto_engine_disconnected"]["operator_confirmed"])
        self.assertTrue(all(item["passed"] for item in evidence["checks"]))
        self.assertIn("runtime_restart", [item["name"] for item in evidence["checks"]])


if __name__ == "__main__":
    unittest.main()
