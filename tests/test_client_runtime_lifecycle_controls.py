import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeLifecycleControlsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "runtime"
        self.root.mkdir()
        manifest = build_client_runtime_manifest(
            project_id="lifecycle-client",
            project_code="AE-2026-000456",
            client_name="Lifecycle Client",
            required_capabilities=["workflow_engine"],
            integrations=[],
            workflow_trigger="manual",
        )
        package = build_client_runtime_package(manifest)
        for name, source in package["files"].items():
            (self.root / name).write_text(source, encoding="utf-8")
        self.package_manifest = {key: value for key, value in package.items() if key != "files"}
        (self.root / "manifest.json").write_text(
            json.dumps(self.package_manifest), encoding="utf-8"
        )
        self.script = self.root / "manage_client_runtime.py"
        spec = importlib.util.spec_from_file_location(
            "generated_client_runtime_lifecycle", self.script
        )
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def tearDown(self):
        self.temp.cleanup()

    def test_status_reports_project_services_and_api_health(self):
        with patch.object(self.module, "_run", return_value="api\nworker\nbackup"), as run, patch.object(
            self.module, "_health", return_value=True
        ), patch("builtins.print") as output:
            with patch("sys.argv", ["manage_client_runtime.py", "status"]):
                self.module.main()
        run.assert_called_once_with(
            ["docker", "compose", "ps", "--services", "--filter", "status=running"],
            self.root,
        )
        report = json.loads(output.call_args.args[0])
        self.assertEqual(report["project_code"], "AE-2026-000456")
        self.assertTrue(report["all_required_services_running"])
        self.assertTrue(report["api_health"])

    def test_start_and_restart_wait_for_api_health(self):
        for action, expected in (
            ("start", ["docker", "compose", "up", "-d"]),
            ("restart", ["docker", "compose", "restart"]),
        ):
            with self.subTest(action=action):
                with patch.object(self.module, "_run", return_value=""), patch.object(
                    self.module, "_wait_for_health", return_value=True
                ) as wait, patch("builtins.print") as output:
                    with patch("sys.argv", ["manage_client_runtime.py", action]):
                        self.module.main()
                wait.assert_called_once_with()
                self.assertEqual(json.loads(output.call_args.args[0])["api_health"], "healthy")

    def test_stop_does_not_remove_runtime_volumes(self):
        with patch.object(self.module, "_run", return_value="") as run, patch(
            "builtins.print"
        ) as output, patch("sys.argv", ["manage_client_runtime.py", "stop"]):
            self.module.main()
        run.assert_called_once_with(["docker", "compose", "stop"], self.root)
        self.assertEqual(json.loads(output.call_args.args[0])["status"], "RUNTIME_STOPPED")

    def test_retirement_requires_confirmation_and_preserves_named_volumes(self):
        with patch.object(self.module, "_run") as run:
            with patch("sys.argv", ["manage_client_runtime.py", "retire"]):
                with self.assertRaises(SystemExit):
                    self.module.main()
            run.assert_not_called()

        with patch.object(self.module, "_run", return_value="") as run, patch(
            "builtins.print"
        ) as output, patch(
            "sys.argv", ["manage_client_runtime.py", "retire", "--confirm-retire"]
        ):
            self.module.main()
        run.assert_called_once_with(["docker", "compose", "down"], self.root)
        report = json.loads(output.call_args.args[0])
        self.assertEqual(report["status"], "RUNTIME_RETIRED")
        self.assertTrue(report["data_volumes_preserved"])

    def test_runtime_identity_must_be_independent_and_project_code_valid(self):
        manifest_path = self.root / "manifest.json"
        original = json.loads(manifest_path.read_text(encoding="utf-8"))
        for changes in (
            {"auto_engine_runtime_dependency": True},
            {"project_code": "unsafe/../../path"},
        ):
            manifest_path.write_text(json.dumps({**original, **changes}), encoding="utf-8")
            with patch("sys.argv", ["manage_client_runtime.py", "status"]), patch.object(
                self.module, "_run"
            ) as run:
                with self.assertRaises(SystemExit):
                    self.module.main()
                run.assert_not_called()
        manifest_path.write_text(json.dumps(original), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
