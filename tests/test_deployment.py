"""Tests for Auto Engine deployment executor."""
import unittest

from app.core.deployment import DeploymentExecutor
from app.core.deployment_authorization import DeploymentAuthorizationResult
from app.core.deployment_target import DeploymentTarget
from app.core.railway_deployment import DeploymentExecutionApproval, RailwayDeploymentResult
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
            "provider_project_id": "railway-project-1",
            "environment_id": "railway-env-1",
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

    def test_railway_production_dispatch_requires_exact_execution_approval(self):
        class FakeAdapter:
            def __init__(self):
                self.calls = []

            def deploy(self, **kwargs):
                self.calls.append(kwargs)
                return RailwayDeploymentResult(
                    status="DEPLOYMENT_TRIGGERED",
                    success=True,
                    project_id="railway-project-1",
                    service_id="app-123",
                    environment_id="railway-env-1",
                    message="Trigger accepted; health is not verified.",
                    deployment_id="deployment-789",
                    rollback_deployment_id="deployment-456",
                    checks=["Client project and service preflight passed."],
                    triggered_at="2026-12-11T12:00:00+00:00",
                )

        adapter = FakeAdapter()
        executor = DeploymentExecutor(
            state=self.state, dry_run=False, railway_adapter=adapter
        )
        approval = DeploymentExecutionApproval(
            project_id="railway-project-1",
            service_id="app-123",
            environment_id="railway-env-1",
            approved_by="Test Client",
            approval_reference="approval-123",
            approved_at="2026-12-11T11:00:00+00:00",
            rollback_deployment_id="deployment-456",
        )
        result = executor.execute(
            self.project,
            self._authorization(True),
            self._target(provider="railway"),
            execution_approval=approval,
        )
        self.assertEqual(result.status, "DEPLOYMENT_TRIGGERED")
        self.assertTrue(result.success)
        self.assertEqual(result.deployment_id, "deployment-789")
        self.assertEqual(result.rollback_deployment_id, "deployment-456")
        self.assertEqual(result.provider_project_id, "railway-project-1")
        self.assertEqual(len(adapter.calls), 1)
        self.assertEqual(adapter.calls[0]["service_id"], "app-123")
        self.assertEqual(adapter.calls[0]["environment_id"], "railway-env-1")

    def test_railway_deployment_is_not_success_until_provider_reports_success(self):
        class FakeAdapter:
            def deploy(self, **kwargs):
                return RailwayDeploymentResult(
                    status="DEPLOYMENT_TRIGGERED",
                    success=True,
                    project_id="railway-project-1",
                    service_id="app-123",
                    environment_id="railway-env-1",
                    message="Trigger accepted.",
                    deployment_id="deployment-789",
                )

            def get_deployment_status(self, deployment_id):
                from app.core.railway_deployment import RailwayDeploymentStatus
                return RailwayDeploymentStatus(deployment_id, "BUILDING")

        executor = DeploymentExecutor(
            state=self.state, dry_run=False, railway_adapter=FakeAdapter()
        )
        approval = DeploymentExecutionApproval(
            project_id="railway-project-1",
            service_id="app-123",
            environment_id="railway-env-1",
            approved_by="Test Client",
            approval_reference="approval-123",
            approved_at="2026-12-11T11:00:00+00:00",
            rollback_deployment_id="deployment-456",
        )
        triggered = executor.execute(
            self.project, self._authorization(True),
            self._target(provider="railway"), execution_approval=approval,
        )
        verified = executor.verify_deployment(triggered)
        self.assertEqual(verified.status, "DEPLOYMENT_PENDING")
        self.assertFalse(verified.success)
        self.assertFalse(verified.health_verified)
        self.assertEqual(verified.provider_status, "BUILDING")

    def test_railway_deployment_success_requires_success_provider_status(self):
        class FakeAdapter:
            def deploy(self, **kwargs):
                return RailwayDeploymentResult(
                    status="DEPLOYMENT_TRIGGERED",
                    success=True,
                    project_id="railway-project-1",
                    service_id="app-123",
                    environment_id="railway-env-1",
                    message="Trigger accepted.",
                    deployment_id="deployment-789",
                )

            def get_deployment_status(self, deployment_id):
                from app.core.railway_deployment import RailwayDeploymentStatus
                return RailwayDeploymentStatus(deployment_id, "SUCCESS")

        executor = DeploymentExecutor(
            state=self.state, dry_run=False, railway_adapter=FakeAdapter()
        )
        approval = DeploymentExecutionApproval(
            project_id="railway-project-1",
            service_id="app-123",
            environment_id="railway-env-1",
            approved_by="Test Client",
            approval_reference="approval-123",
            approved_at="2026-12-11T11:00:00+00:00",
            rollback_deployment_id="deployment-456",
        )
        triggered = executor.execute(
            self.project, self._authorization(True),
            self._target(provider="railway"), execution_approval=approval,
        )
        verified = executor.verify_deployment(triggered)
        self.assertEqual(verified.status, "DEPLOYMENT_HEALTHY")
        self.assertTrue(verified.success)
        self.assertTrue(verified.health_verified)

    def test_railway_production_dispatch_without_adapter_is_blocked(self):
        executor = DeploymentExecutor(state=self.state, dry_run=False)
        result = executor.execute(
            self.project,
            self._authorization(True),
            self._target(provider="railway"),
        )
        self.assertEqual(result.status, "DISABLED")
        self.assertIsNone(result.deployment_id)

    def test_railway_production_requires_provider_project_and_environment(self):
        class FakeAdapter:
            def deploy(self, **kwargs):
                raise AssertionError("Adapter must not be called.")

        executor = DeploymentExecutor(
            state=self.state, dry_run=False, railway_adapter=FakeAdapter()
        )
        result = executor.execute(
            self.project,
            self._authorization(True),
            self._target(provider="railway", environment_id=None),
        )
        self.assertEqual(result.status, "TARGET_REJECTED")

    def test_deployment_updates_engine_state(self):
        self.executor.execute(self.project, self._authorization(True))
        self.assertEqual(self.state.last_action, "deployment_execution_attempt")


if __name__ == "__main__":
    unittest.main()
