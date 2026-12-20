import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeBackupTests(unittest.TestCase):
    def test_backup_and_restore_preserve_job_results_and_create_safety_copy(self):
        manifest = build_client_runtime_manifest(
            project_id="backup-client-1",
            client_name="Backup Test",
            project_code="AE-2026-000001",
            required_capabilities=["workflow_engine"],
            integrations=[],
            workflow_trigger="manual",
        )
        package = build_client_runtime_package(manifest)
        self.assertIn("backup_client_runtime.py", package["files"])
        self.assertIn("backup_data:/backups", package["files"]["docker-compose.yml"])
        self.assertIn("backup_data:", package["files"]["docker-compose.yml"])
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
            backups = root / "backups"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, status TEXT, result_json TEXT)")
                db.execute("INSERT INTO jobs(status,result_json) VALUES('completed','{\"count\":7}')")
            environment = dict(os.environ, CLIENT_DATABASE_PATH=str(database))
            command = [sys.executable, str(script), "--database", str(database),
                       "--backup-dir", str(backups), "--backup"]
            result = subprocess.run(command, capture_output=True, text=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stderr)
            evidence = json.loads(result.stdout)
            backup_file = Path(evidence["backup_file"])
            self.assertTrue(backup_file.is_file())
            with sqlite3.connect(database) as db:
                db.execute("DELETE FROM jobs")
            restore = subprocess.run(
                [sys.executable, str(script), "--database", str(database),
                 "--backup-dir", str(backups), "--restore", str(backup_file),
                 "--confirm-services-stopped"],
                capture_output=True, text=True, env=environment,
            )
            self.assertEqual(restore.returncode, 0, restore.stderr)
            restored = json.loads(restore.stdout)
            self.assertEqual(restored["status"], "RESTORE_VERIFIED")
            self.assertTrue(Path(restored["pre_restore_backup"]).is_file())
            with sqlite3.connect(database) as db:
                row = db.execute("SELECT status,result_json FROM jobs").fetchone()
                self.assertEqual(row, ("completed", "{\"count\":7}"))
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_restore_rejects_backup_from_another_project(self):
        manifest = build_client_runtime_manifest(
            project_id="backup-client-2",
            client_name="Backup Test",
            project_code="AE-2026-000002",
            required_capabilities=["workflow_engine"],
            integrations=[],
            workflow_trigger="manual",
        )
        package = build_client_runtime_package(manifest)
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
            backup = root / "foreign.sqlite3"
            with sqlite3.connect(backup) as db:
                db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY)")
            backup.with_suffix(".sqlite3.json").write_text(json.dumps({
                "schema_version": "1.0",
                "project_id": "different-project",
                "project_code": "AE-2026-000001",
                "database_file": backup.name,
                "sha256": "0" * 64,
                "integrity_check": "ok",
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(script), "--database", str(root / "target.sqlite3"),
                 "--backup-dir", str(root / "backups"), "--restore", str(backup),
                 "--confirm-services-stopped"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "target.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
