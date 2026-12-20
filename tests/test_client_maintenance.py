import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.client_handover import ClientHandoverEvidence, ClientHandoverManager
from app.core.client_maintenance import (
    ClientMaintenanceManager,
    MaintenanceAuthorization,
    MaintenanceChangeEvidence,
    MaintenanceClosureEvidence,
    MaintenanceEngagementError,
)
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class ClientMaintenanceManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(base_dir=Path(self.temp.name))
        self.project = Project(project_id="MAINT-1", client_name="Example Client", project_code="AE-2026-000001")
        handover = ClientHandoverEvidence(
            artifact_export={
                "status": "exported", "project_id": "MAINT-1",
                "project_code": "AE-2026-000001", "artifact_count": 1, "manifest": "manifest.json",
            },
            qa_passed=True,
            client_acceptance_reference="client-acceptance-1",
            ownership_transfer_reference="ownership-transfer-1",
            delivery_mode="file_delivery",
            operations_guide_reference="operations.md",
            limitations_acknowledged=True,
        )
        ClientHandoverManager(self.memory).hand_over(self.project, handover)
        self.manager = ClientMaintenanceManager(self.memory)

    def tearDown(self):
        self.temp.cleanup()

    def authorization(self, **overrides):
        now = datetime.now(timezone.utc)
        values = {
            "project_id": "MAINT-1",
            "authorized_by": "client-owner@example.test",
            "authorization_reference": "CLIENT-AUTH-001",
            "scope": ["api/authentication"],
            "allowed_actions": ["diagnose", "patch", "deploy"],
            "access_reference": "temporary-role-grant-001",
            "authorized_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=2)).isoformat(),
        }
        values.update(overrides)
        return MaintenanceAuthorization(**values)

    def change(self, **overrides):
        values = {
            "scope_item": "api/authentication",
            "action": "patch",
            "summary": "Correct token refresh handling.",
            "version_before": "1.2.0",
            "version_after": "1.2.1",
            "tests_passed": True,
            "test_evidence_reference": "test-run-101",
            "delivery_reference": "release-1.2.1",
            "rollback_reference": "rollback-1.2.0",
        }
        values.update(overrides)
        return MaintenanceChangeEvidence(**values)

    def test_maintenance_requires_a_recorded_client_handover(self):
        project = Project(project_id="NO-HANDOVER")
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.open_engagement(
                project,
                self.authorization(project_id="NO-HANDOVER"),
            )

    def test_open_engagement_requires_matching_project_and_client_authorization(self):
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.open_engagement(
                self.project,
                self.authorization(project_id="OTHER-PROJECT"),
            )
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.open_engagement(
                self.project,
                self.authorization(authorization_reference=""),
            )

    def test_only_one_active_engagement_per_project(self):
        first = self.manager.open_engagement(self.project, self.authorization())
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.open_engagement(self.project, self.authorization(
                authorization_reference="CLIENT-AUTH-002"
            ))
        self.assertEqual(first.status, "active")

    def test_change_must_be_within_authorized_scope_and_action(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.record_change(
                self.project, opened.engagement_id,
                self.change(scope_item="billing/payments"),
            )
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.record_change(
                self.project, opened.engagement_id,
                self.change(action="delete"),
            )

    def test_mutating_change_requires_rollback_reference(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.record_change(
                self.project, opened.engagement_id,
                self.change(rollback_reference=None),
            )

    def test_failed_change_must_be_fixed_before_engagement_closes(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        failed = self.manager.record_change(
            self.project, opened.engagement_id,
            self.change(tests_passed=False, test_evidence_reference="failed-tests-1"),
        )
        self.assertEqual(failed["status"], "blocked")
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.close_engagement(
                self.project, opened.engagement_id,
                MaintenanceClosureEvidence("return-1", "revoked-1", "1.2.1"),
            )

        passed = self.manager.record_change(
            self.project, opened.engagement_id,
            self.change(test_evidence_reference="passed-tests-2"),
        )
        self.assertEqual(passed["status"], "verified")
        self.assertEqual(
            self.project.agent_outputs["maintenance_engagements"][0]["changes"][0]["status"],
            "superseded",
        )

    def test_closure_requires_client_return_and_access_revocation(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        self.manager.record_change(self.project, opened.engagement_id, self.change())
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.close_engagement(
                self.project, opened.engagement_id,
                MaintenanceClosureEvidence("return-1", "", "1.2.1"),
            )
        closed = self.manager.close_engagement(
            self.project, opened.engagement_id,
            MaintenanceClosureEvidence("client-return-1", "access-revoked-1", "1.2.1"),
        )
        self.assertEqual(closed.status, "completed")
        self.assertEqual(self.project.status, "handed_over")

    def test_revocation_ends_engagement_and_prevents_further_changes(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        revoked = self.manager.revoke_engagement(
            self.project,
            opened.engagement_id,
            revoked_by="client-owner",
            revocation_reference="access-revoked-2",
        )
        self.assertEqual(revoked.status, "revoked")
        with self.assertRaises(MaintenanceEngagementError):
            self.manager.record_change(self.project, opened.engagement_id, self.change())

    def test_authorization_record_stores_access_reference_not_secret(self):
        opened = self.manager.open_engagement(self.project, self.authorization())
        record = self.project.agent_outputs["maintenance_engagements"][0]
        self.assertEqual(record["engagement_id"], opened.engagement_id)
        self.assertEqual(record["authorization"]["access_reference"], "temporary-role-grant-001")
        self.assertNotIn("password", str(record).lower())
        self.assertNotIn("token_value", str(record).lower())


if __name__ == "__main__":
    unittest.main()
