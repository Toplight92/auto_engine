"""Tests for scheduled archive backup and verified retention."""
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory
from app.memory.scheduled_archive_backup import ScheduledArchiveBackup


class FakeQuiescence:
    def __init__(self, confirmed=True):
        self.confirmed = confirmed
        self.entered = 0
        self.exited = 0

    @contextmanager
    def pause_writers(self):
        self.entered += 1
        try:
            yield self.confirmed
        finally:
            self.exited += 1


class ScheduledArchiveBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.projects = self.root / "projects"
        self.deliverables = self.root / "deliverables"
        self.deliverables.mkdir()
        (self.deliverables / "handover.json").write_text('{"ready": true}', encoding="utf-8")
        self.memory = ProjectMemory(self.projects)
        self.memory.save_project(Project(
            project_id="scheduled-project-001",
            title="Scheduled Backup Test",
            client_name="Test Client",
            description="Test project",
        ))
        self.controller = FakeQuiescence()
        self.backup = ScheduledArchiveBackup(
            self.memory,
            self.controller,
            self.root / "backups",
            self.deliverables,
            keep_last=2,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_scheduled_backup_pauses_verifies_and_includes_deliverables(self):
        result = self.backup.run_once()
        self.assertEqual(result["status"], "SCHEDULED_BACKUP_VERIFIED")
        self.assertEqual(result["verification"]["status"], "BACKUP_VERIFIED")
        self.assertEqual(self.controller.entered, 1)
        self.assertEqual(self.controller.exited, 1)
        self.assertTrue(
            (Path(result["backup"]["backup_path"]) / "external/client_deliverables/handover.json").is_file()
        )

    def test_backup_fails_closed_without_quiescence_confirmation(self):
        controller = FakeQuiescence(confirmed=False)
        backup = ScheduledArchiveBackup(
            self.memory, controller, self.root / "blocked", self.deliverables
        )
        with self.assertRaisesRegex(RuntimeError, "quiescence"):
            backup.run_once()
        self.assertFalse((self.root / "blocked").exists())
        self.assertEqual(controller.exited, 1)

    def test_retention_keeps_newest_verified_backups(self):
        first = self.backup.run_once()["backup"]["backup_path"]
        second = self.backup.run_once()["backup"]["backup_path"]
        third = self.backup.run_once()["backup"]["backup_path"]
        self.assertTrue(Path(first).exists())
        self.assertFalse(Path(second).exists())
        self.assertTrue(Path(third).exists())
        remaining = list((self.root / "backups").glob("project-archive-*"))
        self.assertEqual(len(remaining), 2)

    def test_retention_preserves_unverified_backup_directories(self):
        self.backup.run_once()
        corrupt = self.root / "backups" / "project-archive-corrupt"
        corrupt.mkdir()
        (corrupt / "manifest.json").write_text("not-json", encoding="utf-8")
        result = self.backup.apply_retention()
        self.assertIn(corrupt.name, result["unverified_preserved"])
        self.assertTrue(corrupt.exists())

    def test_retention_requires_at_least_one_backup(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            ScheduledArchiveBackup(
                self.memory, self.controller, self.root / "backups",
                self.deliverables, keep_last=0
            )


if __name__ == "__main__":
    unittest.main()
