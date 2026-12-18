"""Approval-gated restoration of historical engineering project records."""
import json
import tempfile
import unittest
from pathlib import Path

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ProjectVersionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(Path(self.temp_dir.name))
        self.project = Project(
            project_id="recoverable-project",
            title="Original Client Portal",
            client_name="Recovery Test Client",
            description="Initial engineering record",
            agent_outputs={"api_key": "current-key-v1", "notes": {"region": "west"}},
        )
        self.memory.save_project(self.project)
        self.project.title = "Revised Client Portal"
        self.project.agent_outputs["api_key"] = "current-key-v2"
        self.memory.save_project(self.project)
        self.project.status = "handed_over"
        self.project.current_stage = "delivery"
        self.project.approvals = [{"type": "client_acceptance", "reference": "ACCEPT-22"}]
        self.project.deployment_readiness = {"state": "historical-current-state"}
        self.memory.save_project(self.project)
        self.code = self.project.project_code

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_preview_is_read_only_and_lists_changed_fields(self):
        before = Path(self.temp_dir.name, self.project.project_id, "project.json").read_bytes()
        preview = self.memory.preview_project_version_restore(self.code, 1)
        after = Path(self.temp_dir.name, self.project.project_id, "project.json").read_bytes()

        self.assertEqual(before, after)
        self.assertEqual(preview["selected_version"], 1)
        self.assertIn("title", preview["changed_fields"])
        self.assertTrue(preview["requires_explicit_approval"])
        self.assertFalse(preview["production_rollback_included"])
        self.assertIn("agent_outputs.api_key", preview["redacted_fields"])

    def test_restore_requires_matching_code_and_named_approval(self):
        with self.assertRaisesRegex(ValueError, "Confirmed project code"):
            self.memory.restore_project_version(
                self.code, 1, confirmed_project_code="AE-0000-000000",
                approved_by="Custodian", approval_reference="APPROVAL-1",
            )
        with self.assertRaisesRegex(ValueError, "approval"):
            self.memory.restore_project_version(
                self.code, 1, confirmed_project_code=self.code,
                approved_by="", approval_reference="APPROVAL-1",
            )

    def test_restore_creates_new_version_preserves_current_controls_and_credentials(self):
        result = self.memory.restore_project_version(
            self.code,
            1,
            confirmed_project_code=self.code,
            approved_by="Project Custodian",
            approval_reference="RECOVERY-APPROVAL-2026-01",
        )
        restored = self.memory.load_project(self.project.project_id)
        versions = self.memory.list_project_versions(self.code)
        history = self.memory.get_history(self.project.project_id)

        self.assertEqual(result["status"], "PROJECT_RECORD_RESTORED")
        self.assertFalse(result["production_rollback_performed"])
        self.assertEqual(restored["title"], "Original Client Portal")
        self.assertEqual(restored["agent_outputs"]["api_key"], "current-key-v2")
        self.assertEqual(restored["status"], "handed_over")
        self.assertEqual(restored["current_stage"], "delivery")
        self.assertEqual(restored["approvals"], [{"type": "client_acceptance", "reference": "ACCEPT-22"}])
        self.assertEqual(restored["deployment_readiness"], {"state": "historical-current-state"})
        self.assertEqual(restored["project_code"], self.code)
        self.assertEqual(len(versions), 4)
        self.assertEqual(versions[0]["version_number"], 4)
        event = [item for item in history if item["event_type"] == "project_version_restored"][-1]
        self.assertEqual(event["details"]["source_version_number"], 1)
        self.assertEqual(event["details"]["approval_reference"], "RECOVERY-APPROVAL-2026-01")
        snapshot_text = json.dumps(self.memory.get_project_version(self.code, 4)["snapshot"])
        self.assertIn("__REDACTED__", snapshot_text)
        self.assertNotIn("current-key-v2", snapshot_text)

    def test_missing_historical_credential_is_not_restored_as_redaction_marker(self):
        current = self.memory.load_project(self.project.project_id)
        del current["agent_outputs"]["api_key"]
        path = Path(self.tempfile_path())
        path.write_text(json.dumps(current), encoding="utf-8")
        result = self.memory.restore_project_version(
            self.code, 1, confirmed_project_code=self.code,
            approved_by="Project Custodian", approval_reference="RECOVERY-2",
        )
        restored = self.memory.load_project(self.project.project_id)
        self.assertNotIn("api_key", restored["agent_outputs"])
        self.assertNotIn("__REDACTED__", json.dumps(restored))

    def tempfile_path(self):
        return Path(self.temp_dir.name, self.project.project_id, "project.json")


if __name__ == "__main__":
    unittest.main()
