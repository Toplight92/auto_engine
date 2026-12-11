import unittest

from app.agents.delivery import DeliveryAgent
from app.core.models import ClientRequest, Project
from app.core.state import EngineState


class DeliveryAgentTests(unittest.TestCase):
    def setUp(self):
        self.state = EngineState()
        self.project = Project(
            project_id="DELIVERY-1",
            client_name="Example Client",
        )
        self.state.set_project(self.project)
        self.agent = DeliveryAgent(state=self.state)
        self.request = ClientRequest(raw_request="Build a client workflow.")

    def test_only_supplied_outputs_are_marked_completed(self):
        package = self.agent.prepare(
            self.request,
            self.project.project_id,
            artifact_evidence={
                "request": self.request,
                "requirements": object(),
                "implementation": None,
                "qa_plan": False,
                "documentation": object(),
            },
        )
        self.assertEqual(
            package.completed_artifacts,
            ["documentation", "requirements", "request"],
        )

    def test_checklist_items_are_not_reported_as_completed_artifacts(self):
        package = self.agent.prepare(self.request, self.project.project_id)
        self.assertEqual(package.completed_artifacts, [])
        self.assertTrue(package.delivery_checklist)
        self.assertTrue(any(
            "No completed project outputs" in item
            for item in package.outstanding_items
        ))

    def test_export_and_handover_remain_outstanding_until_implemented(self):
        package = self.agent.prepare(
            self.request,
            self.project.project_id,
            artifact_evidence={"documentation": object()},
        )
        self.assertTrue(any(
            "Export the actual client deliverables" in item
            for item in package.outstanding_items
        ))
        self.assertFalse(package.production_ready)


if __name__ == "__main__":
    unittest.main()
