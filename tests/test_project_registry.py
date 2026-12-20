"""Tests for permanent project identity and indexed archive lookup."""

import json
from datetime import datetime, timezone
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ProjectRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(Path(self.temp_dir.name))

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_project(self, project_id, title, client="Example Client", status="active"):
        return Project(
            project_id=project_id,
            title=title,
            client_name=client,
            description="Original client brief",
            status=status,
        )

    def test_saving_project_assigns_permanent_human_readable_code(self):
        project = self.make_project("internal-001", "Customer Portal")
        self.memory.save_project(project)

        self.assertRegex(project.project_code, r"^AE-\d{4}-\d{6}$")
        stored = self.memory.load_project_object(project.project_code)
        self.assertEqual(stored.project_id, "internal-001")
        self.assertEqual(stored.project_code, project.project_code)

    def test_project_code_is_stable_when_project_is_saved_again(self):
        project = self.make_project("internal-002", "Inventory App")
        self.memory.save_project(project)
        original_code = project.project_code

        project.status = "handed_over"
        self.memory.save_project(project)

        self.assertEqual(project.project_code, original_code)
        record = self.memory.get_project_registry_record(original_code)
        self.assertEqual(record["archive_status"], "archived")

    def test_search_matches_project_code_name_and_client(self):
        project = self.make_project("internal-003", "Clinic Booking System", "North Clinic")
        self.memory.save_project(project)

        self.assertEqual(
            self.memory.search_projects("Clinic")[0]["project_code"],
            project.project_code,
        )
        self.assertEqual(
            self.memory.search_projects("", client_name="North Clinic")[0]["project_id"],
            "internal-003",
        )

    def test_archive_is_an_index_flag_and_does_not_move_project_files(self):
        project = self.make_project(
            "internal-004", "Reporting Dashboard", status="handed_over"
        )
        self.memory.save_project(project)
        project_file = Path(self.temp_dir.name) / project.project_id / "project.json"

        archived = self.memory.archive_project(project.project_code)

        self.assertEqual(archived["archive_status"], "archived")
        self.assertTrue(project_file.is_file())
        self.assertIsNotNone(self.memory.load_project_object(project.project_code))


    def test_legacy_project_is_assigned_a_code_when_recovered(self):
        legacy_dir = Path(self.temp_dir.name) / "legacy-project"
        legacy_dir.mkdir()
        (legacy_dir / "project.json").write_text(
            json.dumps({
                "project_id": "legacy-project",
                "title": "Legacy Website",
                "client_name": "Legacy Client",
                "description": "Previously stored project",
                "status": "handed_over",
                "current_stage": "delivery",
                "requirements": [],
                "integrations": [],
                "agent_outputs": {},
                "client_updates": [],
                "approvals": [],
                "deployment_readiness": {},
            }),
            encoding="utf-8",
        )

        recovered = self.memory.load_project_object("legacy-project")

        self.assertIsNotNone(recovered.project_code)
        self.assertEqual(
            self.memory.load_project_object(recovered.project_code).project_id,
            "legacy-project",
        )
        persisted = json.loads((legacy_dir / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(persisted["project_code"], recovered.project_code)


    def test_project_can_be_renamed_without_changing_its_code(self):
        project = self.make_project("internal-rename", "Initial title")
        self.memory.save_project(project)
        original_code = project.project_code

        renamed = self.memory.rename_project(original_code, "Operations Portal")

        self.assertEqual(renamed["title"], "Operations Portal")
        self.assertEqual(renamed["project_code"], original_code)
        self.assertEqual(
            self.memory.search_projects("Operations Portal")[0]["project_code"],
            original_code,
        )


    def write_legacy_project(self, project_id, title, project_code=None):
        project_dir = Path(self.temp_dir.name) / project_id
        project_dir.mkdir()
        payload = {
            "project_id": project_id,
            "title": title,
            "client_name": "Archive Client",
            "description": "Legacy project snapshot",
            "status": "handed_over",
            "current_stage": "delivery",
            "requirements": [],
            "integrations": [],
            "agent_outputs": {},
            "client_updates": [],
            "approvals": [],
            "deployment_readiness": {},
        }
        if project_code:
            payload["project_code"] = project_code
        project_file = project_dir / "project.json"
        project_file.write_text(json.dumps(payload), encoding="utf-8")
        return project_file

    def test_bulk_migration_dry_run_does_not_change_project_files(self):
        project_file = self.write_legacy_project("legacy-dry", "Dry Run Project")
        original = project_file.read_bytes()

        result = self.memory.migrate_legacy_projects(dry_run=True)

        self.assertTrue(result["complete"])
        self.assertEqual(result["scanned"], 1)
        self.assertEqual(result["registered"], 0)
        self.assertEqual(project_file.read_bytes(), original)
        self.assertIsNone(self.memory.registry.get_by_project_id("legacy-dry"))

    def test_bulk_migration_backfills_codes_and_preserves_history(self):
        project_file = self.write_legacy_project("legacy-apply", "Legacy Portal")
        history_file = Path(self.temp_dir.name) / "legacy-apply" / "history.json"
        history = [{"event_type": "old_event", "details": {"kept": True}}]
        history_file.write_text(json.dumps(history), encoding="utf-8")
        original_history = history_file.read_bytes()

        result = self.memory.migrate_legacy_projects(batch_size=1, dry_run=False)

        self.assertTrue(result["complete"])
        self.assertEqual(result["registered"], 1)
        self.assertEqual(result["codes_backfilled"], 1)
        recovered = self.memory.load_project_object("legacy-apply")
        self.assertRegex(recovered.project_code, r"^AE-\d{4}-\d{6}$")
        self.assertEqual(history_file.read_bytes(), original_history)
        self.assertEqual(json.loads(project_file.read_text())["project_code"], recovered.project_code)

    def test_bulk_migration_is_idempotent(self):
        self.write_legacy_project("legacy-repeat", "Repeat Project")
        first = self.memory.migrate_legacy_projects(dry_run=False)
        code = self.memory.registry.get_by_project_id("legacy-repeat")["project_code"]

        second = self.memory.migrate_legacy_projects(dry_run=False)

        self.assertEqual(first["codes_backfilled"], 1)
        self.assertEqual(second["codes_backfilled"], 0)
        self.assertEqual(self.memory.registry.get_by_project_id("legacy-repeat")["project_code"], code)

    def test_imported_current_year_code_advances_next_generated_sequence(self):
        year = datetime.now(timezone.utc).year
        self.write_legacy_project(
            "legacy-numbered",
            "Previously Numbered Project",
            project_code=f"AE-{year}-000009",
        )
        self.write_legacy_project("legacy-next", "Next Project")

        self.memory.migrate_legacy_projects(batch_size=1, dry_run=False)

        imported = self.memory.registry.get_by_project_id("legacy-numbered")
        generated = self.memory.registry.get_by_project_id("legacy-next")
        self.assertEqual(imported["project_code"], f"AE-{year}-000009")
        self.assertEqual(generated["project_code"], f"AE-{year}-000010")

    def test_bulk_migration_skips_invalid_snapshot_and_continues(self):
        self.write_legacy_project("legacy-valid", "Valid Project")
        invalid_dir = Path(self.temp_dir.name) / "legacy-invalid"
        invalid_dir.mkdir()
        (invalid_dir / "project.json").write_text("{not-json", encoding="utf-8")

        result = self.memory.migrate_legacy_projects(dry_run=False)

        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["registered"], 1)
        self.assertIsNotNone(self.memory.registry.get_by_project_id("legacy-valid"))
        self.assertIsNone(self.memory.registry.get_by_project_id("legacy-invalid"))

    def test_bulk_migration_skips_symlinked_project_directories(self):
        self.write_legacy_project("legacy-real", "Real Project")
        link = Path(self.temp_dir.name) / "legacy-link"
        try:
            link.symlink_to(Path(self.temp_dir.name) / "legacy-real", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks are unavailable on this platform.")

        result = self.memory.migrate_legacy_projects(dry_run=False)

        self.assertEqual(result["scanned"], 1)
        self.assertIsNone(self.memory.registry.get_by_project_id("legacy-link"))

    def test_unknown_code_does_not_resolve(self):
        self.assertIsNone(self.memory.load_project_object("AE-2099-999999"))

    def test_concurrent_project_creation_allocates_unique_codes(self):
        def create(index):
            project = self.make_project(f"parallel-{index}", f"Project {index}")
            self.memory.save_project(project)
            return project.project_code

        with ThreadPoolExecutor(max_workers=8) as pool:
            codes = list(pool.map(create, range(24)))

        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(len(self.memory.search_projects("", limit=100)), 24)


if __name__ == "__main__":
    unittest.main()
