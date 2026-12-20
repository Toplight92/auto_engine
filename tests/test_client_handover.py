import tempfile
import unittest
from pathlib import Path

from app.core.client_handover import (
    ClientHandoverEvidence,
    ClientHandoverManager,
)
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ClientHandoverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(base_dir=Path(self.temp.name))
        self.manager = ClientHandoverManager(project_memory=self.memory)
        self.project = Project(project_id="CLIENT-42", client_name="Example Client", project_code="AE-2026-000042")

    def tearDown(self):
        self.temp.cleanup()

    def evidence(self, **overrides):
        values = {
            "artifact_export": {
                "status": "exported",
                "project_id": self.project.project_id,
                "project_code": self.project.project_code,
                "artifact_count": 2,
                "manifest": "/deliverables/manifest.json",
            },
            "qa_passed": True,
            "client_acceptance_reference": "acceptance-record-42",
            "ownership_transfer_reference": "repository-invitation-42",
            "delivery_mode": "file_delivery",
            "operations_guide_reference": "operations-guide.pdf",
            "limitations_acknowledged": True,
        }
        values.update(overrides)
        return ClientHandoverEvidence(**values)

    def test_handover_is_blocked_without_required_evidence(self):
        result = self.manager.hand_over(
            self.project,
            self.evidence(qa_passed=False, ownership_transfer_reference=""),
        )
        self.assertFalse(result.handed_over)
        self.assertEqual(result.status, "HANDOVER_BLOCKED")
        self.assertTrue(any("Quality assurance" in item for item in result.blockers))
        self.assertTrue(any("ownership/access" in item for item in result.blockers))

    def test_file_delivery_handover_records_client_ownership_and_state(self):
        result = self.manager.hand_over(self.project, self.evidence())
        self.assertTrue(result.handed_over)
        self.assertFalse(result.independence_verified)
        self.assertEqual(self.project.current_stage, "handed_over")
        self.assertEqual(self.project.status, "handed_over")
        saved = self.memory.load_project(self.project.project_id)
        self.assertEqual(saved["status"], "handed_over")
        history = self.memory.get_history(self.project.project_id)
        self.assertTrue(any(x.get("event_type") == "client_handover_completed" for x in history))

    def test_hosted_delivery_requires_healthy_deployment(self):
        result = self.manager.hand_over(
            self.project,
            self.evidence(delivery_mode="hosted_application"),
        )
        self.assertFalse(result.handed_over)
        self.assertTrue(any("not verified healthy" in item for item in result.blockers))

    def test_hosted_delivery_accepts_verified_healthy_deployment(self):
        result = self.manager.hand_over(
            self.project,
            self.evidence(
                delivery_mode="hosted_application",
                deployment_status="DEPLOYMENT_HEALTHY",
                deployment_health_verified=True,
            ),
        )
        self.assertTrue(result.handed_over)
        self.assertEqual(result.status, "HANDED_OVER")
        self.assertFalse(result.independence_verified)

    def test_artifact_export_must_match_permanent_project_code(self):
        result = self.manager.hand_over(
            self.project,
            self.evidence(artifact_export={
                "status": "exported",
                "project_id": self.project.project_id,
                "project_code": "AE-2026-999999",
                "artifact_count": 1,
            }),
        )
        self.assertFalse(result.handed_over)
        self.assertTrue(any("project code" in item for item in result.blockers))

    def test_artifact_export_must_belong_to_same_project(self):
        result = self.manager.hand_over(
            self.project,
            self.evidence(artifact_export={
                "status": "exported",
                "project_id": "SOMEONE-ELSE",
                "project_code": self.project.project_code,
                "artifact_count": 1,
            }),
        )
        self.assertFalse(result.handed_over)
        self.assertTrue(any("does not belong" in item for item in result.blockers))


if __name__ == "__main__":
    unittest.main()
