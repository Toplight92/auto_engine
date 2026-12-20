import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeBackupPolicyTests(unittest.TestCase):
    def _package(self):
        manifest = build_client_runtime_manifest(
            project_id="backup-policy-client",
            client_name="Backup Policy Test",
            project_code="AE-2026-000123",
            required_capabilities=["workflow_engine"],
            integrations=[],
            workflow_trigger="manual",
        )
        return manifest, build_client_runtime_package(manifest)

    def test_generated_runtime_has_independent_backup_service_and_defaults(self):
        manifest, package = self._package()
        files = package["files"]
        self.assertIn("backup", package["required_services"])
        self.assertIn("backup_scheduler.py", files)
        self.assertIn('command: ["python","backup_scheduler.py"]', files["docker-compose.yml"])
        self.assertIn("backup_data:/backups", files["docker-compose.yml"])
        self.assertIn("CLIENT_BACKUP_INTERVAL_SECONDS=86400", files[".env.example"])
        self.assertIn("newest 14 backups", files["README.md"])
        for name in ("backup_scheduler.py", "backup_client_runtime.py"):
            compile(files[name], name, "exec")

    def test_pruning_removes_only_expired_verified_routine_backups(self):
        manifest, package = self._package()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            runtime.mkdir()
            (runtime / "manifest.json").write_text(json.dumps({
                "project_id": manifest["project_id"],
                "project_code": manifest["project_code"],
                "auto_engine_runtime_dependency": False,
            }), encoding="utf-8")
            script = runtime / "backup_client_runtime.py"
            script.write_text(package["files"]["backup_client_runtime.py"], encoding="utf-8")
            database = root / "client.sqlite3"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, status TEXT)")
                db.execute("INSERT INTO jobs(status) VALUES('completed')")
            backups = root / "backups"
            environment = dict(os.environ, CLIENT_DATABASE_PATH=str(database))
            command = [
                sys.executable, str(script), "--database", str(database),
                "--backup-dir", str(backups), "--backup",
            ]
            paths = []
            for _ in range(3):
                result = subprocess.run(command, capture_output=True, text=True, env=environment)
                self.assertEqual(result.returncode, 0, result.stderr)
                paths.append(Path(json.loads(result.stdout)["backup_file"]))

            # Make the first two routine backups older than the retention window.
            for path in paths[:2]:
                metadata_path = path.with_suffix(path.suffix + ".json")
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                metadata["created_at"] = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
                metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

            # A pre-restore safety copy must never be deleted by routine retention.
            safety = paths[1]
            safety_meta = safety.with_suffix(safety.suffix + ".json")
            safety_data = json.loads(safety_meta.read_text(encoding="utf-8"))
            safety_data["purpose"] = "pre_restore_safety_copy"
            safety_meta.write_text(json.dumps(safety_data), encoding="utf-8")

            prune = subprocess.run(
                [sys.executable, str(script), "--database", str(database),
                 "--backup-dir", str(backups), "--prune", "--keep-last", "1",
                 "--retention-days", "30"],
                capture_output=True, text=True, env=environment,
            )
            self.assertEqual(prune.returncode, 0, prune.stderr)
            report = json.loads(prune.stdout)
            self.assertEqual(report["status"], "BACKUP_RETENTION_APPLIED")
            self.assertEqual(report["deleted_count"], 1)
            self.assertFalse(paths[0].exists())
            self.assertTrue(paths[1].exists())
            self.assertTrue(paths[2].exists())

    def test_pruning_rejects_unbounded_retention_values(self):
        manifest, package = self._package()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime = root / "runtime"
            runtime.mkdir()
            (runtime / "manifest.json").write_text(json.dumps({
                "project_id": manifest["project_id"],
                "project_code": manifest["project_code"],
                "auto_engine_runtime_dependency": False,
            }), encoding="utf-8")
            script = runtime / "backup_client_runtime.py"
            script.write_text(package["files"]["backup_client_runtime.py"], encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(script), "--prune", "--backup-dir", str(root / "backups"),
                 "--keep-last", "0"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--keep-last must be between 1 and 365", result.stderr)


if __name__ == "__main__":
    unittest.main()
