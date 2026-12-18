"""Tests for immutable, secret-redacted project snapshot history."""
import json
import tempfile
import unittest
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ProjectVersionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(Path(self.temp_dir.name))

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_project(self):
        return Project(
            project_id="versioned-project",
            title="Initial Client Portal",
            client_name="Version Test Client",
            description="Version history test",
        )

    def test_project_saves_create_retrievable_immutable_versions(self):
        project = self.make_project()
        self.memory.save_project(project)
        first = self.memory.list_project_versions(project.project_code)
        first_file = Path(self.temp_dir.name) / first[0]["snapshot_path"]
        first_bytes = first_file.read_bytes()

        project.title = "Updated Client Portal"
        self.memory.save_project(project)

        versions = self.memory.list_project_versions(project.project_code)
        self.assertEqual([item["version_number"] for item in versions], [2, 1])
        old = self.memory.get_project_version(project.project_code, 1)
        new = self.memory.get_project_version(project.project_code, 2)
        self.assertEqual(old["snapshot"]["title"], "Initial Client Portal")
        self.assertEqual(new["snapshot"]["title"], "Updated Client Portal")
        self.assertEqual(first_file.read_bytes(), first_bytes)

    def test_identical_saves_do_not_create_duplicate_versions(self):
        project = self.make_project()
        self.memory.save_project(project)
        self.memory.save_project(project)

        versions = self.memory.list_project_versions(project.project_code)

        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["version_number"], 1)

    def test_version_snapshots_redact_secret_values(self):
        project = self.make_project()
        project.agent_outputs = {
            "api_key": "never-store-this-api-key",
            "provider": {
                "clientSecret": "never-store-this-secret",
                "endpoint": "https://example.invalid",
            },
            "safe_note": "keep this note",
        }
        self.memory.save_project(project)

        stored = self.memory.get_project_version(project.project_code, 1)
        snapshot = stored["snapshot"]
        snapshot_text = json.dumps(snapshot)

        self.assertNotIn("never-store-this-api-key", snapshot_text)
        self.assertNotIn("never-store-this-secret", snapshot_text)
        self.assertEqual(snapshot["agent_outputs"]["api_key"], "__REDACTED__")
        self.assertEqual(
            snapshot["agent_outputs"]["provider"]["clientSecret"],
            "__REDACTED__",
        )
        self.assertIn("agent_outputs.api_key", stored["version"]["redacted_fields"])
        self.assertEqual(snapshot["agent_outputs"]["safe_note"], "keep this note")

    def test_version_checksum_detects_tampering(self):
        project = self.make_project()
        self.memory.save_project(project)
        record = self.memory.list_project_versions(project.project_code)[0]
        snapshot_file = Path(self.temp_dir.name) / record["snapshot_path"]
        snapshot_file.write_text('{"tampered": true}', encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "checksum"):
            self.memory.version_store.read_version(project.project_id, 1)

    def test_project_updates_create_new_versions(self):
        project = self.make_project()
        self.memory.save_project(project)
        self.memory.update_project(
            project.project_id,
            {"title": "Renamed through update API"},
        )

        versions = self.memory.list_project_versions(project.project_code)
        self.assertEqual(len(versions), 2)
        self.assertEqual(
            self.memory.get_project_version(project.project_code, 2)["snapshot"]["title"],
            "Renamed through update API",
        )

    def test_legacy_migration_creates_initial_baseline_version(self):
        project_dir = Path(self.temp_dir.name) / "legacy-baseline"
        project_dir.mkdir()
        snapshot = {
            "project_id": "legacy-baseline",
            "title": "Existing Project",
            "client_name": "Legacy Client",
            "description": "Existing snapshot",
            "status": "handed_over",
            "current_stage": "delivery",
            "requirements": [],
            "integrations": [],
            "agent_outputs": {},
            "client_updates": [],
            "approvals": [],
            "deployment_readiness": {},
        }
        (project_dir / "project.json").write_text(
            json.dumps(snapshot),
            encoding="utf-8",
        )

        result = self.memory.migrate_legacy_projects(dry_run=False)
        versions = self.memory.list_project_versions("legacy-baseline")

        self.assertEqual(result["registered"], 1)
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["change_note"], "Historical project baseline")
        self.assertEqual(
            self.memory.get_project_version("legacy-baseline", 1)["snapshot"]["title"],
            "Existing Project",
        )


if __name__ == "__main__":
    unittest.main()
