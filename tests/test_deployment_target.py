"""Tests for client-owned deployment target validation."""
import unittest

from app.core.deployment_target import (
    DeploymentTarget,
    validate_deployment_target,
)
from app.core.models import Project


class DeploymentTargetTests(unittest.TestCase):
    def setUp(self):
        self.project = Project(
            project_id="project-1",
            client_name="Example Client",
            description="Client product deployment.",
        )
        self.target = DeploymentTarget(
            project_id="project-1",
            target_type="application",
            provider="example-host",
            target_id="app-123",
            owner_name="Example Client",
            owner_account_id="client-account-9",
            client_controlled=True,
            control_verified=True,
            credential_reference="secret-store://client/deploy",
        )

    def test_accepts_verified_client_owned_target(self):
        result = validate_deployment_target(self.project, self.target)
        self.assertTrue(result.valid)
        self.assertEqual(result.status, "VALIDATED")
        self.assertEqual(result.errors, [])

    def test_rejects_target_for_another_project(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "project_id": "other-project"}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn(
            "Deployment target belongs to a different project.",
            result.errors,
        )

    def test_rejects_owner_that_does_not_match_client(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "owner_name": "Auto Engine"}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn(
            "Deployment target ownership does not match the client.",
            result.errors,
        )

    def test_rejects_unverified_control(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "control_verified": False}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn(
            "Client control of the destination has not been verified.",
            result.errors,
        )

    def test_rejects_unsupported_target_type(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "target_type": "auto_engine_hosted"}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn("Deployment target type is not supported.", result.errors)

    def test_rejects_missing_client_account_identifier(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "owner_account_id": " "}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn(
            "The client-owned provider account ID is required.",
            result.errors,
        )

    def test_rejects_destination_not_client_controlled(self):
        target = DeploymentTarget(
            **{**self.target.__dict__, "client_controlled": False}
        )
        result = validate_deployment_target(self.project, target)
        self.assertFalse(result.valid)
        self.assertIn(
            "The deployment destination is not declared client-controlled.",
            result.errors,
        )


if __name__ == "__main__":
    unittest.main()
