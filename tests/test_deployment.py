"""Tests for Auto Engine deployment executor."""
import unittest

from app.core.deployment import DeploymentExecutor
from app.core.deployment_authorization import DeploymentAuthorizationResult
from app.core.deployment_target import DeploymentTarget
from app.core.models import Project
from app.core.state import EngineState


class DeploymentExecutorTests(unittest.TestCase):
    def setUp(self):
        self.state = EngineState()
        self.executor = DeploymentExecutor(state=self.state, dry_run=True)
        self.project = Project(
            project_id="test-project",
            client_name="Test Client",
            description="Deployment test project.",
        )

    def _authorization(self, authorized, project_id=None):
        return DeploymentAuthorizationResult(
            project_id=project_id or self.project.project_id,
            authorized=authorized,
            status="AUTHORIZED" if authorized else "DENIED",
        )

    def _target(self, **overrides):
        values = {
            "project_id": self.project.project_id,
            "target_type": "application",
            "provider": "example-host",
            "target_id": "app-123",
            "owner_name": "Test Client",
            "owner_account_id": "client-account",
            "client_controlled": True,
            "control_verified": True,
        }
        values.update(overrides)
        return DeploymentTarget(**values)

    def test_unauthorized_deployment_is_blocked(self):
        result = self.executor.execute(self.project, self._authorization(False))
        self.assertFalse(result.success)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.steps, [])

    def test_authorized_dry_run_succeeds(self):
        result = self.executor.execute(self.project, self._authorization(True))
        self.assertTrue(result.success)
        self.assertEqual(result.status, "SIMULATED_SUCCESS")
        self.assertEqual(result.mode, "dry_run")

    def test_dry_run_contains_expected_steps(self):
        result = self.executor.execute(self.project, self._authorization(True))
        self.assertEqual(len(result.steps), 5)
        self.assertEqual(
            [step.step_id for step in result.steps],
            ["DEP-001", "DEP-002", "DEP-003", "DEP-004", "DEP-005"],
        )
        self.assertTrue(all(step.status == "simulated" for step in result.steps))

    def test_valid_client_target_is_validated_in_dry_run(self):
        result = self.executor.execute(
            self.project, self._authorization(True), self._target()
        )
        self.assertTrue(result.success)
        self.assertEqual(result.target["validation_status"], "VALIDATED")
        self.assertEqual(result.target["provider"], "example-host")
        self.assertEqual(len(result.steps), 6)
        self.assertEqual(result.steps[1].status, "validated")

    def test_unverified_client_target_blocks_dry_run(self):
        result = self.executor.execute(
            self.project,
            self._authorization(True),
            self._target(control_verified=False),
        )
        self.assertFalse(result.success)
        self.assertEqual(result.status, "TARGET_REJECTED")
        self.assertEqual(result.steps, [])
        self.assertIn(
            "Client control of the destination has not been verified.",
            result.target["errors"],
        )

    def test_authorization_for_another_project_is_rejected(self):
        result = self.executor.execute(
            self.project,
            self._authorization(True, project_id="different-project"),
        )
        self.assertFalse(result.success)
        self.assertEqual(result.status, "BLOCKED")
        self.assertIn("different project", result.error)

    def test_production_deployment_is_disabled(self):
        executor = DeploymentExecutor(state=self.state, dry_run=False)
        result = executor.execute(self.project, self._authorization(True), self._target())
        self.assertFalse(result.success)
        self.assertEqual(result.status, "DISABLED")
        self.assertEqual(result.mode, "production")
        self.assertEqual(result.steps, [])

    def test_deployment_updates_engine_state(self):
        self.executor.execute(self.project, self._authorization(True))
        self.assertEqual(self.state.last_action, "deployment_execution_attempt")


if __name__ == "__main__":
    unittest.main()
