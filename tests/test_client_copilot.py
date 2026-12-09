"""Tests for stage-by-stage custodian guidance."""
import unittest

from app.client.copilot import ClientCopilot
from app.core.models import Project
from app.core.state import EngineState


class ClientCopilotTests(unittest.TestCase):
    def setUp(self):
        self.copilot = ClientCopilot(state=EngineState())

    def test_report_teaches_custodian_and_prepares_client_question(self):
        project = Project(
            project_id="CUSTODIAN-1",
            client_name="Example Client",
            current_stage="architecture",
        )
        report = self.copilot.generate_report(project)
        self.assertEqual(report.stage, "architecture")
        self.assertTrue(report.plain_language_explanation)
        self.assertTrue(report.technical_explanation)
        self.assertTrue(report.learning_note)
        self.assertTrue(report.custodian_action)
        self.assertTrue(report.suggested_client_question)
        self.assertIn("Example Client", report.client_message)

    def test_stage_timeline_is_persisted_and_updated_without_duplicates(self):
        project = Project(
            project_id="CUSTODIAN-2",
            current_stage="requirements",
        )
        first = self.copilot.record_stage_update(project)
        second = self.copilot.record_stage_update(project)
        self.assertEqual(first.stage, second.stage)
        self.assertEqual(len(project.agent_outputs["custodian_timeline"]), 1)
        project.current_stage = "classification"
        self.copilot.record_stage_update(project)
        self.assertEqual(
            [item["stage"] for item in project.agent_outputs["custodian_timeline"]],
            ["requirements", "classification"],
        )

    def test_capability_upgrade_is_in_completed_stage_order(self):
        project = Project(
            project_id="CUSTODIAN-3",
            current_stage="architecture",
        )
        report = self.copilot.generate_report(project)
        self.assertIn("capability_upgrade", report.completed)
        self.assertEqual(report.completed[-1], "capability_upgrade")


if __name__ == "__main__":
    unittest.main()
