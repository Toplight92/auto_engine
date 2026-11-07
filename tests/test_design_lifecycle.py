"""Tests for the UI/UX design lifecycle path."""

import unittest

from app.core.lifecycle import ProjectLifecycle
from app.core.models import Project
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class UIDesignLifecycleTests(unittest.TestCase):
    def test_design_handoff_completion_is_terminal(self):
        state = EngineState()
        memory = ProjectMemory()
        lifecycle = ProjectLifecycle(
            state=state,
            project_memory=memory,
        )

        project = Project(
            project_id="design-lifecycle-test",
            client_name="Design Lifecycle Client",
            status=ProjectLifecycle.ACTIVE,
        )

        lifecycle.mark_ready_for_final_review(project)
        lifecycle.mark_design_handoff_completed(project)

        self.assertEqual(
            project.status,
            ProjectLifecycle.DESIGN_HANDOFF_COMPLETED,
        )
        self.assertIn(
            ProjectLifecycle.DESIGN_HANDOFF_COMPLETED,
            ProjectLifecycle.TERMINAL_STATES,
        )

        saved_path = memory.save_project(project)

        self.assertTrue(saved_path.exists())

    def test_design_handoff_cannot_return_to_deployment(self):
        state = EngineState()
        memory = ProjectMemory()
        lifecycle = ProjectLifecycle(
            state=state,
            project_memory=memory,
        )

        project = Project(
            project_id="design-lifecycle-terminal-test",
            client_name="Design Lifecycle Client",
            status=ProjectLifecycle.ACTIVE,
        )

        lifecycle.mark_ready_for_final_review(project)
        lifecycle.mark_design_handoff_completed(project)

        with self.assertRaises(RuntimeError):
            lifecycle.mark_authorized_for_deployment(project)


if __name__ == "__main__":
    unittest.main()
