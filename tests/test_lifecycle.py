"""Tests for Auto Engine project lifecycle management."""

import unittest

from app.core.lifecycle import ProjectLifecycle
from app.core.models import Project
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class ProjectLifecycleTests(unittest.TestCase):
    """Verify controlled project lifecycle transitions."""

    def setUp(self):
        self.state = EngineState()
        self.memory = ProjectMemory()
        self.lifecycle = ProjectLifecycle(
            state=self.state,
            project_memory=self.memory,
        )

        self.project = Project(
            project_id="lifecycle-test",
            client_name="Test Client",
            description="Lifecycle test project.",
        )

    def test_project_can_move_through_lifecycle(self):
        """A project can progress through the defined lifecycle states."""

        self.lifecycle.mark_active(self.project)
        self.assertEqual(
            self.project.status,
            ProjectLifecycle.ACTIVE,
        )

        self.lifecycle.mark_ready_for_final_review(self.project)
        self.assertEqual(
            self.project.status,
            ProjectLifecycle.READY_FOR_FINAL_REVIEW,
        )

        self.lifecycle.mark_authorized_for_deployment(self.project)
        self.assertEqual(
            self.project.status,
            ProjectLifecycle.AUTHORIZED_FOR_DEPLOYMENT,
        )

        self.lifecycle.mark_deployment_simulated(self.project)
        self.assertEqual(
            self.project.status,
            ProjectLifecycle.DEPLOYMENT_SIMULATED,
        )

    def test_blocked_project_cannot_be_authorized_directly(self):
        """A blocked project must not bypass readiness and become authorized."""

        self.lifecycle.mark_active(self.project)
        self.lifecycle.mark_ready_for_final_review(self.project)
        self.lifecycle.mark_blocked_for_deployment(self.project)

        with self.assertRaises(RuntimeError):
            self.lifecycle.mark_authorized_for_deployment(self.project)

        self.assertEqual(
            self.project.status,
            ProjectLifecycle.BLOCKED_FOR_DEPLOYMENT,
        )

    def test_deployment_cannot_skip_authorization(self):
        """Deployment states cannot be reached before authorization."""

        self.lifecycle.mark_active(self.project)
        self.lifecycle.mark_ready_for_final_review(self.project)

        with self.assertRaises(RuntimeError):
            self.lifecycle.mark_deployment_simulated(self.project)

        self.assertEqual(
            self.project.status,
            ProjectLifecycle.READY_FOR_FINAL_REVIEW,
        )

    def test_unknown_status_is_rejected(self):
        """Unknown lifecycle states must be rejected."""

        with self.assertRaises(ValueError):
            self.lifecycle.transition(
                self.project,
                "invalid_status",
            )

    def test_deployed_project_is_terminal(self):
        """A deployed project cannot transition again."""

        self.lifecycle.mark_active(self.project)
        self.lifecycle.mark_ready_for_final_review(self.project)
        self.lifecycle.mark_authorized_for_deployment(self.project)
        self.lifecycle.mark_deployed(self.project)

        self.assertEqual(
            self.project.status,
            ProjectLifecycle.DEPLOYED,
        )

        with self.assertRaises(RuntimeError):
            self.lifecycle.mark_active(self.project)

    def test_snapshot_returns_current_state(self):
        """Lifecycle snapshots expose project status and stage."""

        self.lifecycle.mark_active(self.project)

        snapshot = self.lifecycle.snapshot(self.project)

        self.assertEqual(
            snapshot["project_id"],
            "lifecycle-test",
        )
        self.assertEqual(
            snapshot["status"],
            ProjectLifecycle.ACTIVE,
        )
        self.assertEqual(
            snapshot["stage"],
            self.project.current_stage,
        )


if __name__ == "__main__":
    unittest.main()
