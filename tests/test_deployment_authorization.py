"""Tests for Auto Engine deployment authorization."""

import unittest

from app.core.deployment_authorization import DeploymentAuthorizationGate
from app.core.models import Project
from app.core.production_gate import ProductionReadinessResult
from app.core.state import EngineState


class DeploymentAuthorizationTests(unittest.TestCase):
    """Verify deployment authorization behavior."""

    def setUp(self):
        self.state = EngineState()
        self.gate = DeploymentAuthorizationGate(state=self.state)

        self.project = Project(
            project_id="test-project",
            client_name="Test Client",
            description="Deployment authorization test project.",
        )

    def _readiness(self, ready):
        return ProductionReadinessResult(
            project_id=self.project.project_id,
            ready=ready,
            status="READY" if ready else "NOT_READY",
        )

    def test_authorization_requires_production_readiness(self):
        """Deployment must be denied when production readiness fails."""

        self.project.approvals.append({"type": "deployment", "status": "approved", "approved_by": "client"})

        result = self.gate.evaluate(
            self.project,
            self._readiness(False),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Production readiness", result.failed_checks)

    def test_authorization_requires_project_approval(self):
        """Deployment must be denied without recorded approval."""

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Required approval recorded", result.failed_checks)

    def test_authorization_rejects_non_deployment_approval(self):
        """Unrelated approvals must not authorize production deployment."""
        self.project.approvals.append(
            {"type": "workflow", "status": "approved", "approved_by": "client"}
        )

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Required approval recorded", result.failed_checks)

    def test_authorization_rejects_approval_without_identity(self):
        """Approval without an approver identity must not authorize deployment."""

        self.project.approvals.append(
            {"type": "deployment", "status": "approved"}
        )

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Required approval recorded", result.failed_checks)

    def test_authorization_rejects_blank_approval_identity(self):
        """Blank approval identity must not authorize deployment."""

        self.project.approvals.append(
            {
                "type": "deployment",
                "status": "approved",
                "approved_by": "   ",
            }
        )

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Required approval recorded", result.failed_checks)

    def test_authorization_rejects_non_string_approval_identity(self):
        """Non-string approval identity must not authorize deployment."""

        self.project.approvals.append(
            {
                "type": "deployment",
                "status": "approved",
                "approved_by": 123,
            }
        )

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertFalse(result.authorized)
        self.assertEqual(result.status, "DENIED")
        self.assertIn("Required approval recorded", result.failed_checks)

    def test_authorization_succeeds_when_requirements_pass(self):
        """Deployment is authorized when readiness and approval pass."""

        self.project.approvals.append({"type": "deployment", "status": "approved", "approved_by": "client"})

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertTrue(result.authorized)
        self.assertEqual(result.status, "AUTHORIZED")
        self.assertEqual(result.failed_checks, [])
        self.assertEqual(result.blocking_reasons, [])

    def test_authorization_does_not_deploy(self):
        """Authorization only decides permission and performs no deployment."""

        self.project.approvals.append({"type": "deployment", "status": "approved", "approved_by": "client"})

        result = self.gate.evaluate(
            self.project,
            self._readiness(True),
        )

        self.assertTrue(result.authorized)
        self.assertEqual(
            self.state.last_action,
            "deployment_authorization_evaluation",
        )


if __name__ == "__main__":
    unittest.main()
