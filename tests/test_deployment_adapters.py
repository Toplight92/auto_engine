"""Tests for provider deployment adapter planning."""
import unittest

from app.core.deployment_adapters import (
    DeploymentAdapterRegistry,
    RailwayDeploymentAdapter,
)
from app.core.deployment_target import (
    DeploymentTarget,
    validate_deployment_target,
)
from app.core.models import Project


class RailwayDeploymentAdapterTests(unittest.TestCase):
    def setUp(self):
        self.project = Project(
            project_id="project-1",
            client_name="Example Client",
            description="Client application.",
        )
        self.target = DeploymentTarget(
            project_id="project-1",
            target_type="application",
            provider="Railway",
            target_id="service-123",
            owner_name="Example Client",
            owner_account_id="client-railway-account",
            client_controlled=True,
            control_verified=True,
        )
        self.adapter = RailwayDeploymentAdapter()

    def test_registry_resolves_provider_case_insensitively(self):
        registry = DeploymentAdapterRegistry([self.adapter])
        self.assertIs(registry.get("RAILWAY"), self.adapter)
        self.assertIsNone(registry.get("unknown-host"))

    def test_creates_non_executable_plan_for_verified_target(self):
        validation = validate_deployment_target(self.project, self.target)
        plan = self.adapter.create_plan(self.target, validation)
        self.assertEqual(plan.status, "CONFIGURATION_REQUIRED")
        self.assertFalse(plan.executable)
        self.assertTrue(plan.operations)
        self.assertIn(
            "Client-approved source repository and branch",
            plan.required_inputs,
        )
        self.assertTrue(any("no Railway API calls" in item for item in plan.warnings))

    def test_rejects_unverified_target(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "control_verified": False}
        )
        validation = validate_deployment_target(self.project, target)
        plan = self.adapter.create_plan(target, validation)
        self.assertEqual(plan.status, "TARGET_REJECTED")
        self.assertFalse(plan.executable)

    def test_rejects_unsupported_target_type(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "target_type": "automation"}
        )
        validation = validate_deployment_target(self.project, target)
        plan = self.adapter.create_plan(target, validation)
        self.assertEqual(plan.status, "UNSUPPORTED_TARGET_TYPE")

    def test_rejects_other_provider(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "provider": "vercel"}
        )
        validation = validate_deployment_target(self.project, target)
        plan = self.adapter.create_plan(target, validation)
        self.assertEqual(plan.status, "UNSUPPORTED_PROVIDER")


if __name__ == "__main__":
    unittest.main()
