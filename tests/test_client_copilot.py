"""Tests for simple Custodian guidance and authorization requests."""
import unittest

from app.client.copilot import ClientCopilot
from app.core.models import Project
from app.core.state import EngineState


class ClientCopilotTests(unittest.TestCase):
    def setUp(self):
        self.copilot = ClientCopilot(state=EngineState())

    def test_report_guides_custodian_in_plain_language(self):
        project = Project(
            project_id="CUSTODIAN-1",
            client_name="Example Client",
            current_stage="architecture",
        )
        report = self.copilot.generate_report(project)
        self.assertEqual(report.stage, "architecture")
        self.assertIn("planning", report.current_work.lower())
        self.assertTrue(report.what_it_means)
        self.assertTrue(report.custodian_action)
        self.assertTrue(report.next_step)
        self.assertEqual(report.authorization_needed, [])

    def test_stage_timeline_is_saved_without_duplicate_updates(self):
        project = Project(
            project_id="CUSTODIAN-2",
            current_stage="requirements",
        )
        first = self.copilot.record_stage_update(project)
        second = self.copilot.record_stage_update(project)
        self.assertEqual(first.to_dict(), second.to_dict())
        self.assertEqual(len(project.agent_outputs["custodian_timeline"]), 1)

        project.current_stage = "implementation"
        self.copilot.record_stage_update(project)
        self.assertEqual(
            [item["stage"] for item in project.agent_outputs["custodian_timeline"]],
            ["requirements", "implementation"],
        )

    def test_pending_project_approval_is_explained_to_custodian(self):
        project = Project(
            project_id="CUSTODIAN-3",
            current_stage="implementation",
            approvals=[{
                "type": "external account access",
                "target": "Client CRM",
                "status": "pending",
                "reason": "The integration needs permission to read customer records.",
            }],
        )
        report = self.copilot.generate_report(project)
        self.assertEqual(len(report.authorization_needed), 1)
        self.assertIn("Client CRM", report.authorization_needed[0])
        self.assertIn("read customer records", report.authorization_needed[0])
        self.assertIn("approve or decline", report.custodian_action)

    def test_completed_approval_is_not_requested_again(self):
        project = Project(
            project_id="CUSTODIAN-4",
            approvals=[{
                "type": "deployment",
                "status": "approved",
                "approved_by": "custodian",
            }],
        )
        self.assertEqual(
            self.copilot.generate_report(project).authorization_needed,
            [],
        )

    def test_pending_capability_implementation_approval_is_explained(self):
        project = Project(
            project_id="CUSTODIAN-5",
            current_stage="capability_upgrade",
            agent_outputs={
                "upgrade_plans": [{
                    "capability": "crm_integration",
                    "approval_request": {
                        "action": "register_implementation",
                        "target": "crm_integration_platform",
                        "status": "pending",
                        "reason": "Approve the tested capability implementation.",
                    },
                }]
            },
        )
        requests = self.copilot.generate_report(project).authorization_needed
        self.assertEqual(len(requests), 1)
        self.assertIn("register_implementation", requests[0])
        self.assertIn("tested capability implementation", requests[0])

    def test_deployment_waiting_for_approval_is_explained(self):
        project = Project(
            project_id="CUSTODIAN-6",
            current_stage="delivery",
            agent_outputs={
                "deployment_authorization": {
                    "authorized": False,
                    "failed_checks": ["Required approval recorded"],
                }
            },
        )
        requests = self.copilot.generate_report(project).authorization_needed
        self.assertEqual(len(requests), 1)
        self.assertIn("production deployment", requests[0])


if __name__ == "__main__":
    unittest.main()
