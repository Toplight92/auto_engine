"""Tests for verified project archive backup and isolated restore."""
import json
import tempfile
import unittest
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ProjectArchiveBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.projects_dir = self.root / "projects"
        self.memory = ProjectMemory(self.projects_dir)
        project = Project(
            project_id="archive-project-001",
            title="Archive Test Portal",
            client_name="Archive Test Client",
            description="Project record for backup tests",
        )
        self.memory.save_project(project)
        self.project_code = project.project_code
        self.memory.record_event(
            project.project_id,
            "test_event",
            {"event_reference": "ARCHIVE-EVENT-1"},
        )
        project.title = "Archive Test Portal Updated"
        self.memory.save_project(project)
        self.backup_root = self.root / "backups"

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_backup(self):
        return self.memory.create_project_archive_backup(
            self.backup_root,
            quiescence_confirmed=True,
        )

    def test_backup_requires_explicit_quiescence_confirmation(self):
        with self.assertRaisesRegex(ValueError, "quiesced"):
            self.memory.create_project_archive_backup(
                self.backup_root,
                quiescence_confirmed=False,
            )
        self.assertFalse(self.backup_root.exists())

    def test_backup_verifies_registry_project_files_history_and_versions(self):
        created = self.create_backup()
        verified = self.memory.verify_project_archive_backup(created["backup_path"])

        self.assertEqual(created["status"], "BACKUP_CREATED")
        self.assertEqual(verified["status"], "BACKUP_VERIFIED")
        self.assertEqual(verified["project_count"], 1)
        self.assertGreaterEqual(verified["file_count"], 4)
        manifest = json.loads((Path(created["backup_path"]) / "manifest.json").read_text())
        self.assertIn("project_registry.sqlite3", manifest["files"])
        self.assertIn("archive-project-001/history.json", manifest["files"])
        self.assertTrue(any(name.startswith("archive-project-001/versions/") for name in manifest["files"]))

    def test_restore_creates_usable_archive_without_touching_live_archive(self):
        created = self.create_backup()
        live_before = (self.projects_dir / "archive-project-001" / "project.json").read_bytes()
        destination = self.root / "recovered-projects"

        restored = self.memory.restore_project_archive_backup(
            created["backup_path"],
            destination,
        )
        recovered_memory = ProjectMemory(destination)
        recovered_project = recovered_memory.load_project_object(self.project_code)
        versions = recovered_memory.list_project_versions(self.project_code)
        history = recovered_memory.get_history("archive-project-001")

        self.assertEqual(restored["status"], "RESTORED_TO_NEW_DIRECTORY")
        self.assertFalse(restored["live_archive_modified"])
        self.assertEqual(recovered_project.title, "Archive Test Portal Updated")
        self.assertEqual(len(versions), 2)
        archived_event = [item for item in history if item["event_type"] == "test_event"][-1]
        self.assertEqual(archived_event["details"]["event_reference"], "ARCHIVE-EVENT-1")
        self.assertEqual(
            (self.projects_dir / "archive-project-001" / "project.json").read_bytes(),
            live_before,
        )

    def test_tampered_backup_is_rejected_before_restore(self):
        created = self.create_backup()
        backup = Path(created["backup_path"])
        project_file = backup / "archive-project-001" / "project.json"
        project_file.write_text('{"project_id":"tampered"}', encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.memory.verify_project_archive_backup(backup)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.memory.restore_project_archive_backup(backup, self.root / "should-not-exist")
        self.assertFalse((self.root / "should-not-exist").exists())

    def test_restore_refuses_nonempty_destination(self):
        created = self.create_backup()
        destination = self.root / "occupied"
        destination.mkdir()
        (destination / "keep.txt").write_text("keep", encoding="utf-8")

        with self.assertRaisesRegex(FileExistsError, "empty"):
            self.memory.restore_project_archive_backup(created["backup_path"], destination)
        self.assertEqual((destination / "keep.txt").read_text(), "keep")

    def test_backup_must_live_outside_project_store(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.memory.create_project_archive_backup(
                self.projects_dir / "nested-backups",
                quiescence_confirmed=True,
            )


if __name__ == "__main__":
    unittest.main()
