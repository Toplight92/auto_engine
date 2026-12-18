"""Tests for scheduled archive backup, retention, and recovery drills."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.archive_automation import (
    BackupAutomationConfig,
    BackupAutomationService,
)
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class BackupAutomationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.projects = self.root / "projects"
        self.deliverables = self.root / "deliverables"
        self.deliverables.mkdir()
        self.artifact = self.deliverables / "delivery-001" / "manifest.json"
        self.artifact.parent.mkdir()
        self.artifact.write_text('{"files":["report.json"]}', encoding="utf-8")
        self.memory = ProjectMemory(self.projects)
        self.memory.save_project(Project(
            project_id="backup-auto-001",
            title="Backup automation test",
            client_name="Test Client",
            description="A project used to exercise automated backups.",
        ))
        self.backups = self.root / "backups"
        self.paused = []
        self.service = self.make_service()

    def tearDown(self):
        self.temp.cleanup()

    def make_service(self, **overrides):
        values = {
            "projects_dir": self.projects,
            "backup_root": self.backups,
            "deliverables_dir": self.deliverables,
            "interval_seconds": 60,
            "retain_last": 2,
            "retain_days": 90,
            "drill_every_n_backups": 1,
        }
        values.update(overrides)
        config = BackupAutomationConfig(**values)
        return BackupAutomationService(
            config,
            pause_writers=lambda: self.paused.append("pause") or True,
            resume_writers=lambda: self.paused.append("resume"),
        )

    def test_backup_requires_successful_runtime_pause(self):
        service = BackupAutomationService(
            self.service.config,
            pause_writers=lambda: False,
            resume_writers=lambda: self.paused.append("resume"),
        )
        result = service.run_once()
        self.assertEqual(result["status"], "SKIPPED")
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.paused, [])

    def test_run_once_verifies_backup_and_runs_isolated_recovery_drill(self):
        live_record = (self.projects / "backup-auto-001" / "project.json").read_bytes()
        live_artifact = self.artifact.read_bytes()
        result = self.service.run_once()

        self.assertEqual(result["status"], "BACKUP_CYCLE_COMPLETED")
        self.assertEqual(result["verification"]["status"], "BACKUP_VERIFIED")
        self.assertEqual(result["recovery_drill"]["status"], "RECOVERY_DRILL_PASSED")
        self.assertEqual(result["recovery_drill"]["project_count"], 1)
        self.assertEqual(result["recovery_drill"]["deliverable_file_count"], 1)
        self.assertFalse(result["recovery_drill"]["live_archive_modified"])
        self.assertFalse(result["recovery_drill"]["live_deliverables_modified"])
        self.assertEqual(self.paused, ["pause", "resume"])
        self.assertEqual(
            (self.projects / "backup-auto-001" / "project.json").read_bytes(),
            live_record,
        )
        self.assertEqual(self.artifact.read_bytes(), live_artifact)
        self.assertFalse(any((self.backups / "recovery-drills").glob("drill-*")))
        reports = list((self.backups / "recovery-drills" / "reports").glob("recovery-drill-*.json"))
        self.assertEqual(len(reports), 1)
        self.assertEqual(json.loads(reports[0].read_text())["status"], "RECOVERY_DRILL_PASSED")

    def test_writer_resume_failure_is_reported_as_critical(self):
        service = BackupAutomationService(
            self.service.config,
            pause_writers=lambda: True,
            resume_writers=lambda: (_ for _ in ()).throw(RuntimeError("resume failed")),
        )
        with self.assertRaisesRegex(RuntimeError, "could not resume"):
            service.run_once()
        self.assertIn("CRITICAL", service.status()["last_error"])

    def test_failed_pause_is_recorded_and_never_resumes_unpaused_runtime(self):
        service = BackupAutomationService(
            self.service.config,
            pause_writers=lambda: False,
            resume_writers=lambda: self.paused.append("resume"),
        )
        result = service.run_once()
        self.assertEqual(result["status"], "SKIPPED")
        self.assertIn("not confirm", service.status()["last_error"])
        self.assertEqual(self.paused, [])

    def test_retention_keeps_recent_backups_and_does_not_delete_unverified_data(self):
        first = self.memory.create_project_archive_backup(
            self.backups, quiescence_confirmed=True,
            additional_sources={"client_deliverables": self.deliverables},
        )
        second = self.memory.create_project_archive_backup(
            self.backups, quiescence_confirmed=True,
            additional_sources={"client_deliverables": self.deliverables},
        )
        first_path = Path(first["backup_path"])
        second_path = Path(second["backup_path"])
        manifest_path = first_path / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["created_at"] = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        unknown = self.backups / "do-not-touch"
        unknown.mkdir()
        (unknown / "keep.txt").write_text("keep", encoding="utf-8")

        service = self.make_service(retain_last=1, retain_days=30, drill_every_n_backups=99)
        result = service.apply_retention()
        self.assertIn(str(first_path), result["deleted"])
        self.assertTrue(second_path.exists())
        self.assertTrue((unknown / "keep.txt").exists())

    def test_tampered_backup_is_never_removed_by_retention(self):
        created = self.memory.create_project_archive_backup(
            self.backups, quiescence_confirmed=True,
            additional_sources={"client_deliverables": self.deliverables},
        )
        backup = Path(created["backup_path"])
        manifest = backup / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["created_at"] = (datetime.now(timezone.utc) - timedelta(days=200)).isoformat()
        manifest.write_text(json.dumps(data), encoding="utf-8")
        (backup / "backup-auto-001" / "project.json").write_text("tampered", encoding="utf-8")

        service = self.make_service(retain_last=1, retain_days=1)
        service.apply_retention()
        self.assertTrue(backup.exists())

    def test_config_rejects_backup_root_inside_live_deliverables(self):
        with self.assertRaisesRegex(ValueError, "deliverables"):
            BackupAutomationConfig(
                projects_dir=self.projects,
                backup_root=self.deliverables / "backups",
                deliverables_dir=self.deliverables,
            )

    def test_scheduler_can_start_and_stop_without_manual_thread_management(self):
        service = self.make_service()
        service.start(run_immediately=False)
        self.assertEqual(service.status()["state"], "RUNNING")
        self.assertTrue(service.stop(timeout=2))
        self.assertEqual(service.status()["state"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
