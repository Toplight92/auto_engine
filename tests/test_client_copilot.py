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
            agent_outputs={"capability_upgrade_result": {"status": "verified"}},
        )
        report = self.copilot.generate_report(project)
        self.assertIn("capability_upgrade", report.completed)
        self.assertEqual(report.completed[-1], "capability_upgrade")

    def test_delivery_guidance_does_not_claim_independence_without_shutdown_evidence(self):
        project = Project(
            project_id="CUSTODIAN-4",
            current_stage="delivery",
            agent_outputs={
                "client_runtime_manifest": {"deployment": {"status": "not_deployed"}},
                "client_runtime_package": {"package_status": "generated_scaffold"},
            },
        )
        report = self.copilot.generate_report(project)
        self.assertIn("NOT VERIFIED", report.independence_status)
        self.assertIn("Not yet selected or recorded", report.delivery_method)
        self.assertIn("separate, authorized maintenance engagement", report.maintenance_boundary)
        self.assertIn("handover", report.handover_explanation.lower())
        self.assertIn("generated scaffold", report.deliverables_summary)
        self.assertIn("Client-specific usage instructions are not yet recorded", report.client_usage_guidance)

    def test_independence_requires_pass_and_auto_engine_shutdown_or_disconnect(self):
        project = Project(
            project_id="CUSTODIAN-5",
            current_stage="delivery",
            agent_outputs={
                "independence_verification": {
                    "passed": True,
                    "auto_engine_stopped": False,
                    "engine_disconnected": False,
                }
            },
        )
        report = self.copilot.generate_report(project)
        self.assertIn("NOT VERIFIED", report.independence_status)

        project.agent_outputs["independence_verification"]["auto_engine_stopped"] = True
        report = self.copilot.generate_report(project)
        self.assertIn("VERIFIED", report.independence_status)

    def test_same_stage_timeline_keeps_changed_milestones(self):
        project = Project(
            project_id="CUSTODIAN-6",
            current_stage="implementation",
            description="Initial implementation milestone",
        )
        self.copilot.record_stage_update(project)
        project.description = "Implementation milestone with integration completed"
        self.copilot.record_stage_update(project)
        timeline = project.agent_outputs["custodian_timeline"]
        self.assertEqual(len(timeline), 2)
        self.assertNotEqual(
            timeline[0]["expected_client_outcome"],
            timeline[1]["expected_client_outcome"],
        )

    def test_report_explains_recorded_components_and_business_value(self):
        project = Project(
            project_id="CUSTODIAN-8",
            current_stage="implementation",
            workflow={
                "trigger": "New customer order",
                "steps": [
                    {"name": "Validate order", "action": "Check required fields"},
                    {"name": "Notify team", "action": "Send order notification"},
                ],
            },
            integrations=[
                {"system": "CRM", "integration_type": "API"},
                {"system": "Email", "integration_type": "SMTP"},
            ],
        )
        report = self.copilot.generate_report(project)
        details = " ".join(report.work_details)
        self.assertIn("New customer order", details)
        self.assertIn("Validate order", details)
        self.assertIn("CRM", details)
        self.assertIn("2 workflow step(s)", report.business_value_explanation)
        self.assertIn("actual automation must", report.business_value_explanation)

    def test_qa_findings_explain_failures_and_required_correction(self):
        project = Project(
            project_id="CUSTODIAN-QA-1",
            current_stage="qa",
            agent_outputs={
                "execution_validation": {
                    "passed": False,
                    "status": "FAILED",
                    "failures": [
                        "Workflow contains pending steps.",
                        "Workflow execution was a dry run, not an actual execution.",
                    ],
                }
            },
        )
        findings = " ".join(self.copilot.generate_report(project).qa_findings)
        self.assertIn("Workflow contains pending steps", findings)
        self.assertIn("dry run", findings)
        self.assertIn("prevent the affected workflow", findings)
        self.assertIn("rerun the relevant test", findings)

    def test_qa_plan_is_not_misrepresented_as_a_passed_test(self):
        project = Project(
            project_id="CUSTODIAN-QA-2",
            current_stage="qa",
            agent_outputs={"qa_plan": {"test_cases": [{"name": "Valid trigger"}]}},
        )
        findings = " ".join(self.copilot.generate_report(project).qa_findings)
        self.assertIn("no QA execution result is recorded", findings)
        self.assertIn("does not mean they passed", findings)

    def test_qa_report_handles_failure_without_failure_details(self):
        project = Project(
            project_id="CUSTODIAN-QA-3",
            current_stage="qa",
            agent_outputs={"qa_result": {"passed": False, "status": "FAILED"}},
        )
        findings = " ".join(self.copilot.generate_report(project).qa_findings)
        self.assertIn("no failure details are stored", findings)
        self.assertIn("before handover", findings)

    def test_upgrade_report_distinguishes_security_registration_from_activation(self):
        project = Project(
            project_id="CUSTODIAN-UPGRADE-1",
            current_stage="capability_upgrade",
            agent_outputs={
                "upgrade_plans": [{
                    "capability": "crm_integration",
                    "status": "implementation_pending",
                    "decision": "registered_implementation_pending",
                    "selected_solution": "Example CRM",
                    "automated_tests_passed": False,
                    "approval_request": None,
                    "reasons": ["Executable implementation is not registered."],
                }]
            },
        )
        report = self.copilot.generate_report(project)
        summary = " ".join(report.capability_upgrade_status)
        self.assertIn("security checks passed", summary.lower())
        self.assertIn("implementation is still pending", summary)
        self.assertIn("remains disabled", summary)
        self.assertIn("not recorded as passed", summary)
        self.assertIn("Example CRM", summary)

    def test_upgrade_report_marks_quarantined_capability_as_blocked(self):
        project = Project(
            project_id="CUSTODIAN-UPGRADE-2",
            current_stage="capability_upgrade",
            agent_outputs={
                "upgrade_plans": [{
                    "capability": "external_data_source",
                    "status": "quarantined",
                    "decision": "quarantine",
                    "quarantined": True,
                    "reasons": ["Sandbox validation failed."],
                }]
            },
        )
        summary = " ".join(self.copilot.generate_report(project).capability_upgrade_status)
        self.assertIn("Quarantined", summary)
        self.assertIn("must not be used", summary)
        self.assertIn("Sandbox validation failed", summary)

    def test_upgrade_report_does_not_assume_activation_when_no_plan_exists(self):
        project = Project(
            project_id="CUSTODIAN-UPGRADE-3",
            current_stage="capability_upgrade",
        )
        summary = " ".join(self.copilot.generate_report(project).capability_upgrade_status)
        self.assertIn("No capability-upgrade plan is recorded", summary)
        self.assertIn("Do not assume", summary)

    def test_prior_stages_are_not_reported_complete_without_recorded_evidence(self):
        project = Project(
            project_id="CUSTODIAN-7",
            current_stage="architecture",
        )
        report = self.copilot.generate_report(project)
        self.assertEqual(report.completed, [])


if __name__ == "__main__":
    unittest.main()
