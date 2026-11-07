"""Tests for Auto Engine deployment executor."""

import unittest

from app.core.deployment import DeploymentExecutor
from app.core.deployment_authorization import (
    DeploymentAuthorizationResult,
)
from app.core.models import Project
from app.core.state import EngineState


class DeploymentExecutorTests(unittest.TestCase):
    """Verify safe deployment execution behavior."""

    def setUp(self):
        self.state = EngineState()
        self.executor = DeploymentExecutor(
            state=self.state,
            dry_run=True,
        )

        self.project = Project(
            project_id="test-project",
            client_name="Test Client",
            description="Deployment test project.",
        )

    def _authorization(self, authorized):
        return DeploymentAuthorizationResult(
            project_id=self.project.project_id,
            authorized=authorized,
            status="AUTHORIZED" if authorized else "DENIED",
        )

    def test_unauthorized_deployment_is_blocked(self):
        """Unauthorized deployment must never execute."""

        result = self.executor.execute(
            self.project,
            self._authorization(False),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(result.mode, "dry_run")
        self.assertEqual(result.steps, [])

    def test_authorized_dry_run_succeeds(self):
        """Authorized deployment should complete safely in dry-run mode."""

        result = self.executor.execute(
            self.project,
            self._authorization(True),
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, "SIMULATED_SUCCESS")
        self.assertEqual(result.mode, "dry_run")

    def test_dry_run_contains_expected_steps(self):
        """Dry-run deployment should expose the planned deployment stages."""

        result = self.executor.execute(
            self.project,
            self._authorization(True),
        )

        self.assertEqual(len(result.steps), 5)

        self.assertEqual(
            [step.step_id for step in result.steps],
            [
                "DEP-001",
                "DEP-002",
                "DEP-003",
                "DEP-004",
                "DEP-005",
            ],
        )

        self.assertTrue(
            all(step.status == "simulated" for step in result.steps)
        )

    def test_production_deployment_is_disabled(self):
        """Production deployment must remain disabled."""

        executor = DeploymentExecutor(
            state=self.state,
            dry_run=False,
        )

        result = executor.execute(
            self.project,
            self._authorization(True),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, "DISABLED")
        self.assertEqual(result.mode, "production")
        self.assertEqual(result.steps, [])

    def test_deployment_updates_engine_state(self):
        """Deployment execution should update engine state."""

        self.executor.execute(
            self.project,
            self._authorization(True),
        )

        self.assertEqual(
            self.state.last_action,
            "deployment_execution_attempt",
        )


if __name__ == "__main__":
    unittest.main()
