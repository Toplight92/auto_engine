"""Tests for permanent project identity and indexed archive lookup."""

import json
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
