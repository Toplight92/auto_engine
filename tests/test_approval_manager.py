"""Tests for durable, scoped approval requests and decisions."""

import json
import tempfile
import unittest
from pathlib import Path

from app.upgrade.approval_manager import ApprovalManager


class ApprovalManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "runtime" / "approvals.json"
        self.manager = ApprovalManager(
            self.path,
            approver_token="test-approver-secret",
            approver_id="authorized_operator",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _request(self):
        return self.manager.create_request(
            action="register_implementation",
            target="reporting_platform",
            version="1.2.0",
            artifact_digest="a" * 64,
            requested_by="upgrade_coordinator",
        )

    def test_request_is_persisted_and_reloaded(self):
        request = self._request()
        restored = ApprovalManager(
            self.path,
            approver_token="test-approver-secret",
            approver_id="authorized_operator",
        ).get_request(request.request_id)

        self.assertIsNotNone(restored)
        self.assertEqual(restored.status, "pending")
        self.assertEqual(restored.artifact_digest, "a" * 64)
        self.assertEqual(restored.action, "register_implementation")

    def test_approval_is_bound_to_exact_action_target_version_and_digest(self):
        request = self._request()
        decision = self.manager.decide(
            request.request_id,
            decision="approved",
            decided_by="authorized_operator",
            reason="Reviewed the tested implementation.",
            approver_token="test-approver-secret",
        )

        self.assertEqual(decision.status, "approved")
        self.assertTrue(self.manager.is_approved_for(
            request.request_id,
            action="register_implementation",
            target="reporting_platform",
            version="1.2.0",
            artifact_digest="a" * 64,
        ))
        self.assertFalse(self.manager.is_approved_for(
            request.request_id,
            action="replace_implementation",
            target="reporting_platform",
            version="1.2.0",
            artifact_digest="a" * 64,
        ))
        self.assertFalse(self.manager.is_approved_for(
            request.request_id,
            action="register_implementation",
            target="reporting_platform",
            version="1.2.0",
            artifact_digest="b" * 64,
        ))

    def test_decision_survives_manager_recreation(self):
        request = self._request()
        self.manager.decide(
            request.request_id,
            decision="rejected",
            decided_by="authorized_operator",
            reason="The requested permissions are excessive.",
            approver_token="test-approver-secret",
        )

        restored = ApprovalManager(
            self.path,
            approver_token="test-approver-secret",
            approver_id="authorized_operator",
        )
        record = restored.get_request(request.request_id)

        self.assertEqual(record.status, "rejected")
        self.assertEqual(record.decided_by, "authorized_operator")
        self.assertFalse(restored.is_approved_for(
            request.request_id,
            action="register_implementation",
            target="reporting_platform",
            version="1.2.0",
            artifact_digest="a" * 64,
        ))

    def test_completed_request_cannot_be_replayed(self):
        request = self._request()
        self.manager.decide(
            request.request_id,
            decision="approved",
            decided_by="authorized_operator",
            reason="Reviewed.",
            approver_token="test-approver-secret",
        )

        with self.assertRaisesRegex(PermissionError, "already been decided"):
            self.manager.decide(
                request.request_id,
                decision="rejected",
                decided_by="authorized_operator",
                reason="Attempted second decision.",
                approver_token="test-approver-secret",
            )

    def test_missing_approver_or_reason_is_rejected(self):
        request = self._request()
        with self.assertRaisesRegex(ValueError, "Approver"):
            self.manager.decide(
                request.request_id,
                decision="approved",
                decided_by=" ",
                reason="Reviewed.",
                approver_token="test-approver-secret",
            )
        with self.assertRaisesRegex(ValueError, "Decision reason"):
            self.manager.decide(
                request.request_id,
                decision="approved",
                decided_by="authorized_operator",
                reason=" ",
                approver_token="test-approver-secret",
            )

    def test_invalid_approver_token_or_identity_is_rejected(self):
        request = self._request()
        with self.assertRaisesRegex(PermissionError, "authentication failed"):
            self.manager.decide(
                request.request_id,
                decision="approved",
                decided_by="authorized_operator",
                reason="Attempted without the secret.",
                approver_token="wrong-secret",
            )
        with self.assertRaisesRegex(PermissionError, "identity is not authorized"):
            self.manager.decide(
                request.request_id,
                decision="approved",
                decided_by="different_operator",
                reason="Attempted as a different operator.",
                approver_token="test-approver-secret",
            )

    def test_tampered_ledger_fails_integrity_verification(self):
        request = self._request()
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        payload["requests"][0]["status"] = "approved"
        self.path.write_text(json.dumps(payload), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "integrity verification failed"):
            ApprovalManager(
                self.path,
                approver_token="test-approver-secret",
                approver_id="authorized_operator",
            )

    def test_missing_operator_configuration_disables_request_creation(self):
        unconfigured = ApprovalManager(
            Path(self.temp_dir.name) / "unconfigured.json",
        )
        with self.assertRaisesRegex(PermissionError, "must be configured"):
            unconfigured.create_request(
                action="register_implementation",
                target="reporting_platform",
                version="1.2.0",
                artifact_digest="a" * 64,
            )

    def test_invalid_action_or_digest_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.create_request(
                action="activate_everything",
                target="reporting_platform",
                version="1.2.0",
                artifact_digest="a" * 64,
            )
        with self.assertRaises(ValueError):
            self.manager.create_request(
                action="register_implementation",
                target="reporting_platform",
                version="1.2.0",
                artifact_digest="not-a-digest",
            )

    def test_corrupt_ledger_fails_closed(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{broken", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "ledger is invalid"):
            ApprovalManager(
                self.path,
                approver_token="test-approver-secret",
                approver_id="authorized_operator",
            )


if __name__ == "__main__":
    unittest.main()
