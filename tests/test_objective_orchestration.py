"""Integration tests for objective analysis in the engineering orchestrator."""

import unittest

from app.core.models import ClientRequest
from app.core.orchestrator import Orchestrator
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class ObjectiveOrchestrationTests(unittest.TestCase):

    def test_objective_capability_gaps_are_audited_before_execution(self):
        orchestrator = Orchestrator(
            state=EngineState(),
            project_memory=ProjectMemory(),
        )

        result = orchestrator.run_engineering_pipeline(
            ClientRequest(
                raw_request="Optimize my LinkedIn presence.",
                client_name="Objective Analysis Test",
                source="objective_analysis_test",
            )
        )

        self.assertFalse(result.success)
        self.assertEqual(result.stage, "capability_upgrade")
        analysis = result.data["objective_analysis"]

        self.assertEqual(analysis.platform, "linkedin")
        self.assertIn(
            "linkedin_profile_analysis",
            analysis.required_capabilities,
        )
        self.assertIn(
            "linkedin_content_optimization",
            result.data["capability_audit"].missing_capabilities,
        )
        self.assertIn(
            "linkedin_performance_analytics",
            result.data["capability_audit"].missing_capabilities,
        )

        # Missing functions are planned for upgrade, but are not silently
        # treated as executable or activated capabilities.
        self.assertTrue(result.data["upgrade_plans"])
        self.assertFalse(result.data["capability_audit"].complete)


if __name__ == "__main__":
    unittest.main()
