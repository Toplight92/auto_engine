"""Tests that client deliverables travel with verified project archive backups."""
import json
import tempfile
import unittest
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ProjectArchiveDeliverablesTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.projects_dir = self.root / "projects"
        self.memory = ProjectMemory(self.projects_dir)
        project = Project(
            project_id="deliverable-project-001",
            title="Client Deliverables Portal",
            client_name="Deliverable Client",
            description="Project for deliverable archive tests",
        )
        self.memory.save_project(project)
        self.project_code = project.project_code
        self.deliverables = self.root / "artifacts" / "client-deliverables"
        package = (
            self.deliverables
            / "deliverable-project-001"
            / "delivery-20261218T110000Z"
        )
        package.mkdir(parents=True)
        (package / "requirements.json").write_text(
            '{"requirements":["secure login","audit trail"]}\n',
            encoding="utf-8",
        )
        (package / "cleaned-data.csv").write_text(
            "customer,total\nA,10\nB,20\n",
            encoding="utf-8",
        )
        (package / "manifest.json").write_text(
            json.dumps({
                "project_id": "deliverable-project-001",
                "artifact_count": 2,
                "files": [
                    {"filename": "requirements.json"},
                    {"filename": "cleaned-data.csv"},
                ],
            }),
            encoding="utf-8",
        )
        self.backup_root = self.root / "backups"

    def tearDown(self):
        self.temp_dir.cleanup()

    def backup(self):
        return self.memory.create_project_archive_backup(
            self.backup_root,
            quiescence_confirmed=True,
            additional_sources={"client_deliverables": self.deliverables},
        )

    def test_deliverables_are_included_and_verified_with_project_archive(self):
        created = self.backup()
        verified = self.memory.verify_project_archive_backup(created["backup_path"])
        manifest = json.loads(
            (Path(created["backup_path"]) / "manifest.json").read_text(encoding="utf-8")
        )

        self.assertEqual(created["status"], "BACKUP_CREATED")
        self.assertEqual(verified["status"], "BACKUP_VERIFIED")
        self.assertEqual(len(created["external_sources"]), 1)
        self.assertTrue(created["external_sources"][0]["available"])
        self.assertEqual(created["external_sources"][0]["file_count"], 3)
        self.assertEqual(
            manifest["external_sources"][0]["name"],
            "client_deliverables",
        )
        self.assertIn(
            "external/client_deliverables/deliverable-project-001/delivery-20261218T110000Z/requirements.json",
            manifest["files"],
        )

    def test_restore_recovers_deliverables_beside_project_archive(self):
        created = self.backup()
        destination = self.root / "recovered"
        result = self.memory.restore_project_archive_backup(
            created["backup_path"],
            destination,
        )
        recovered_file = (
            destination
            / "external"
            / "client_deliverables"
            / "deliverable-project-001"
            / "delivery-20261218T110000Z"
            / "requirements.json"
        )
        self.assertEqual(result["status"], "RESTORED_TO_NEW_DIRECTORY")
        self.assertEqual(
            recovered_file.read_text(encoding="utf-8"),
            '{"requirements":["secure login","audit trail"]}\n',
        )
        recovered_memory = ProjectMemory(destination)
        self.assertEqual(
            recovered_memory.load_project_object(self.project_code).title,
            "Client Deliverables Portal",
        )

    def test_deliverable_tampering_is_rejected(self):
        created = self.backup()
        package_file = (
            Path(created["backup_path"])
            / "external"
            / "client_deliverables"
            / "deliverable-project-001"
            / "delivery-20261218T110000Z"
            / "cleaned-data.csv"
        )
        package_file.write_text("tampered\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.memory.verify_project_archive_backup(created["backup_path"])

    def test_missing_deliverables_root_is_recorded_without_failing_backup(self):
        missing = self.root / "not-created-yet"
        created = self.memory.create_project_archive_backup(
            self.backup_root,
            quiescence_confirmed=True,
            additional_sources={"client_deliverables": missing},
        )
        self.assertEqual(created["status"], "BACKUP_CREATED")
        self.assertFalse(created["external_sources"][0]["available"])
        verified = self.memory.verify_project_archive_backup(created["backup_path"])
        self.assertEqual(verified["status"], "BACKUP_VERIFIED")

    def test_restore_cannot_be_nested_inside_backup_or_live_archive(self):
        created = self.backup()
        backup_path = Path(created["backup_path"])
        with self.assertRaisesRegex(ValueError, "source backup"):
            self.memory.restore_project_archive_backup(
                backup_path,
                backup_path / "nested-recovery",
            )
        with self.assertRaisesRegex(ValueError, "live project archive"):
            self.memory.restore_project_archive_backup(
                backup_path,
                self.projects_dir / "nested-recovery",
            )


if __name__ == "__main__":
    unittest.main()
