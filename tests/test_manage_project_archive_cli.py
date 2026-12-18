"""CLI tests for the Custodian project archive commands."""
import argparse
import tempfile
import unittest
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory
from scripts.manage_project_archive import _build_parser, run


class ManageProjectArchiveCliTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.projects = self.root / "projects"
        self.memory = ProjectMemory(self.projects)
        self.memory.save_project(Project(
            project_id="cli-project-001",
            title="CLI Test Project",
            client_name="CLI Test Client",
            description="CLI archive test",
        ))
        self.deliverables = self.root / "deliverables"
        self.deliverables.mkdir()
        (self.deliverables / "delivery.txt").write_text("client output", encoding="utf-8")
        self.backups = self.root / "backups"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_backup_command_requires_write_pause_attestation(self):
        args = argparse.Namespace(
            command="backup",
            projects_dir=str(self.projects),
            backup_root=str(self.backups),
            deliverables_dir=str(self.deliverables),
            confirm_writes_paused=False,
        )
        with self.assertRaisesRegex(ValueError, "Stop project writers"):
            run(args)
        self.assertFalse(self.backups.exists())

    def test_backup_verify_restore_cli_workflow(self):
        parser = _build_parser()
        args = parser.parse_args([
            "--projects-dir", str(self.projects),
            "backup",
            "--backup-root", str(self.backups),
            "--deliverables-dir", str(self.deliverables),
            "--confirm-writes-paused",
        ])
        created = run(args)
        self.assertEqual(created["status"], "BACKUP_CREATED")

        verify_args = argparse.Namespace(
            command="verify",
            projects_dir=str(self.projects),
            backup_path=created["backup_path"],
        )
        verified = run(verify_args)
        self.assertEqual(verified["status"], "BACKUP_VERIFIED")

        destination = self.root / "restored"
        restore_args = argparse.Namespace(
            command="restore",
            projects_dir=str(self.projects),
            backup_path=created["backup_path"],
            destination=str(destination),
        )
        restored = run(restore_args)
        self.assertEqual(restored["status"], "RESTORED_TO_NEW_DIRECTORY")
        self.assertEqual(
            (destination / "external" / "client_deliverables" / "delivery.txt").read_text(encoding="utf-8"),
            "client output",
        )


if __name__ == "__main__":
    unittest.main()
