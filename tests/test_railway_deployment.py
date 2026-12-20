"""Tests for guarded Railway GraphQL deployment integration."""
import unittest

from app.core.railway_deployment import (
    DeploymentExecutionApproval,
    RailwayDeploymentAdapter,
)


class FakeRailwayTransport:
    def __init__(self, *, deployments=None):
        self.deployments = deployments or []
        self.calls = []

    def execute(self, query, variables):
        self.calls.append((query, variables))
        if "ProjectTokenScope" in query:
            return {"projectToken": {"projectId": "project-1", "environmentId": "env-1"}}
        if "ServiceForDeployment" in query:
            return {"service": {"id": "service-1", "projectId": "project-1"}}
        if "ProjectEnvironments" in query:
            return {"environments": {"edges": [{"node": {"id": "env-1", "name": "production"}}]}}
        if "RecentServiceDeployments" in query:
            return {"deployments": {"edges": [{"node": item} for item in self.deployments]}}
        if "DeployClientService" in query:
            return {"serviceInstanceDeployV2": "deployment-new"}
        if "DeploymentStatus" in query:
            return {"deployment": {"id": variables["deploymentId"], "status": "SUCCESS", "createdAt": "2026-12-11T12:00:00+00:00"}}
        raise AssertionError("Unexpected GraphQL operation")


class RailwayDeploymentAdapterTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeRailwayTransport(
            deployments=[{"id": "deployment-old", "status": "SUCCESS"}]
        )
        self.adapter = RailwayDeploymentAdapter(
            self.transport, production_enabled=True
        )
        self.approval = DeploymentExecutionApproval(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            approved_by="Client Owner",
            approval_reference="approval-2026-001",
            approved_at="2026-12-11T10:00:00+00:00",
            rollback_deployment_id="deployment-old",
        )

    def test_read_deployment_status_confirms_success(self):
        result = self.adapter.get_deployment_status("deployment-new")
        self.assertEqual(result.deployment_id, "deployment-new")
        self.assertEqual(result.status, "SUCCESS")
        self.assertTrue(result.healthy)
        self.assertFalse(result.failed)

    def test_read_deployment_status_preserves_pending_state(self):
        self.transport.execute = lambda query, variables: {
            "deployment": {"id": variables["deploymentId"], "status": "BUILDING"}
        }
        result = self.adapter.get_deployment_status("deployment-new")
        self.assertEqual(result.status, "BUILDING")
        self.assertFalse(result.healthy)
        self.assertFalse(result.failed)

    def test_read_deployment_status_marks_crash_as_failure(self):
        self.transport.execute = lambda query, variables: {
            "deployment": {"id": variables["deploymentId"], "status": "CRASHED"}
        }
        result = self.adapter.get_deployment_status("deployment-new")
        self.assertTrue(result.failed)
        self.assertFalse(result.healthy)

    def test_deployment_is_triggered_only_after_provider_preflight(self):
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=self.approval,
        )
        self.assertTrue(result.success)
        self.assertEqual(result.status, "DEPLOYMENT_TRIGGERED")
        self.assertEqual(result.deployment_id, "deployment-new")
        self.assertIn("Railway service belongs to the requested project.", result.checks)
        self.assertEqual(self.transport.calls[-1][1], {
            "serviceId": "service-1",
            "environmentId": "env-1",
        })

    def test_production_disabled_by_default_and_makes_no_provider_calls(self):
        transport = FakeRailwayTransport()
        adapter = RailwayDeploymentAdapter(transport)
        result = adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=self.approval,
        )
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(transport.calls, [])

    def test_missing_client_control_blocks_before_provider_call(self):
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=False,
            approval=self.approval,
        )
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(self.transport.calls, [])

    def test_approval_for_another_environment_is_rejected(self):
        approval = DeploymentExecutionApproval(
            **{**self.approval.__dict__, "environment_id": "other-env"}
        )
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=approval,
        )
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(self.transport.calls, [])

    def test_provider_project_token_scope_is_checked(self):
        self.transport.execute = lambda query, variables: (
            {"projectToken": {"projectId": "other-project", "environmentId": "env-1"}}
            if "ProjectTokenScope" in query
            else {}
        )
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=self.approval,
        )
        self.assertEqual(result.status, "PREFLIGHT_FAILED")
        self.assertIn("not scoped", result.errors[0])

    def test_wrong_service_project_is_rejected(self):
        original = self.transport.execute

        def wrong_project(query, variables):
            if "ServiceForDeployment" in query:
                return {"service": {"id": "service-1", "projectId": "other-project"}}
            return original(query, variables)

        self.transport.execute = wrong_project
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=self.approval,
        )
        self.assertEqual(result.status, "PREFLIGHT_FAILED")
        self.assertIn("different project", result.errors[0])

    def test_unrecognized_rollback_target_blocks_deployment(self):
        approval = DeploymentExecutionApproval(
            **{**self.approval.__dict__, "rollback_deployment_id": "not-this-service"}
        )
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=approval,
        )
        self.assertEqual(result.status, "BLOCKED")
        self.assertEqual(
            self.transport.calls[-1][0].strip().split()[0],
            "query",
        )
        self.assertFalse(any("DeployClientService" in query for query, _ in self.transport.calls))

    def test_first_deployment_requires_explicit_no_rollback_acknowledgement(self):
        self.transport.deployments = []
        approval = DeploymentExecutionApproval(
            **{
                **self.approval.__dict__,
                "rollback_deployment_id": None,
                "first_deployment_without_rollback_approved": True,
            }
        )
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=approval,
        )
        self.assertEqual(result.status, "DEPLOYMENT_TRIGGERED")


    def test_existing_deployment_cannot_use_first_deployment_waiver(self):
        approval = DeploymentExecutionApproval(
            **{
                **self.approval.__dict__,
                "rollback_deployment_id": None,
                "first_deployment_without_rollback_approved": True,
            }
        )
        result = self.adapter.deploy(
            project_id="project-1",
            service_id="service-1",
            environment_id="env-1",
            client_control_verified=True,
            approval=approval,
        )
        self.assertEqual(result.status, "BLOCKED")
        self.assertIn("existing deployment", result.errors[0])
        self.assertFalse(any("DeployClientService" in query for query, _ in self.transport.calls))


if __name__ == "__main__":
    unittest.main()
