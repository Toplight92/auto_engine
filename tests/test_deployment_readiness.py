import tempfile
import unittest
from pathlib import Path

from app.core.deployment_readiness import DeploymentReadinessManager
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class DeploymentReadinessManagerTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(Path(self.temp_dir.name))
        self.manager = DeploymentReadinessManager(self.memory)

        self.project = Project(
            project_id="readiness-manager-test",
            client_name="Test Client",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_set_readiness_persists_evidence(self):
        result = self.manager.set_readiness(
            self.project,
            "client_acceptance",
            True,
            source="client_approval",
            evidence="Client approved final acceptance.",
        )

        self.assertTrue(result["client_acceptance"])
        self.assertEqual(len(result["history"]), 1)
        self.assertEqual(result["history"][0]["source"], "client_approval")

        loaded = self.memory.load_project_object(
            self.project.project_id
        )

        self.assertIsNotNone(loaded)
        self.assertTrue(
            loaded.deployment_readiness["client_acceptance"]
        )

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.set_readiness(
                self.project,
                "deployment_authorized",
                True,
                source="test",
            )

    def test_non_boolean_value_is_rejected(self):
        with self.assertRaises(TypeError):
            self.manager.set_readiness(
                self.project,
                "secure_credentials",
                "yes",
                source="test",
            )

    def test_missing_source_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager.set_readiness(
                self.project,
                "provider_configuration",
                True,
                source="",
            )

    def test_invalid_source_cannot_assert_qa_validation(self):
        with self.assertRaises(ValueError):
            self.manager.set_readiness(
                self.project,
                "qa_validation",
                True,
                source="implementation",
                evidence="Implementation completed.",
            )

        self.assertFalse(
            self.project.deployment_readiness.get("qa_validation", False)
        )

    def test_invalid_source_cannot_assert_secure_credentials(self):
        with self.assertRaises(ValueError):
            self.manager.set_readiness(
                self.project,
                "secure_credentials",
                True,
                source="implementation",
                evidence="Implementation completed.",
            )

        self.assertFalse(
            self.project.deployment_readiness.get("secure_credentials", False)
        )

    def test_readiness_update_creates_audit_event(self):
        self.manager.set_readiness(
            self.project,
            "monitoring_logging",
            True,
            source="operations_check",
            evidence="Monitoring and logging verified.",
        )

        history = self.memory.get_history(
            self.project.project_id
        )

        events = [
            event
            for event in history
            if event["event_type"] == "deployment_readiness_updated"
        ]

        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0]["details"]["field"],
            "monitoring_logging",
        )
        self.assertTrue(events[0]["details"]["value"])

    def test_complete_readiness_allows_production_gate(self):
        from app.agents.delivery import DeliveryAgent
        from app.core.models import ClientRequest
        from app.core.production_gate import ProductionReadinessGate
        from app.core.state import EngineState

        state = EngineState()
        state.set_project(self.project)

        manager = DeploymentReadinessManager(self.memory)

        manager.set_readiness(
            self.project,
            "qa_validation",
            True,
            source="qa_validation",
            evidence="QA validation passed.",
        )

        manager.set_readiness(
            self.project,
            "client_acceptance",
            True,
            source="client_approval",
        )
        manager.set_readiness(
            self.project,
            "provider_configuration",
            True,
            source="integration_check",
        )
        manager.set_readiness(
            self.project,
            "secure_credentials",
            True,
            source="credential_check",
        )
        manager.set_readiness(
            self.project,
            "monitoring_logging",
            True,
            source="operations_check",
        )

        request = ClientRequest(
            raw_request="Production readiness integration test.",
            client_name=self.project.client_name,
            source="regression_test",
        )

        delivery = DeliveryAgent(state=state)
        package = delivery.prepare(
            request,
            self.project.project_id,
            artifact_evidence={
                "implementation": object(),
                "qa_plan": object(),
            },
        )

        gate = ProductionReadinessGate(state=state)
        result = gate.evaluate(package)

        self.assertTrue(result.ready)
        self.assertEqual(result.status, "READY_FOR_PRODUCTION")
        self.assertEqual(len(self.project.deployment_readiness["history"]), 5)


    def test_multiple_updates_preserve_history(self):
        self.manager.set_readiness(
            self.project,
            "client_acceptance",
            True,
            source="client_approval",
        )

        self.manager.set_readiness(
            self.project,
            "provider_configuration",
            True,
            source="integration_check",
        )

        self.assertEqual(
            len(self.project.deployment_readiness["history"]),
            2,
        )

        self.assertTrue(
            self.project.deployment_readiness["client_acceptance"]
        )
        self.assertTrue(
            self.project.deployment_readiness["provider_configuration"]
        )


    def test_full_readiness_history_survives_disk_reload(self):
        updates = [
            (
                "qa_validation",
                "qa_validation",
                "QA validation passed.",
            ),
            (
                "client_acceptance",
                "client_approval",
                "Client approved final acceptance.",
            ),
            (
                "provider_configuration",
                "integration_check",
                "Provider configuration verified.",
            ),
            (
                "secure_credentials",
                "credential_check",
                "Secure production credentials verified.",
            ),
            (
                "monitoring_logging",
                "operations_check",
                "Monitoring and logging verified.",
            ),
        ]

        for field, source, evidence in updates:
            self.manager.set_readiness(
                self.project,
                field,
                True,
                source=source,
                evidence=evidence,
            )

        loaded = self.memory.load_project_object(
            self.project.project_id
        )

        self.assertIsNotNone(loaded)
        self.assertIsNotNone(loaded.deployment_readiness)

        readiness = loaded.deployment_readiness

        self.assertTrue(readiness["qa_validation"])
        self.assertTrue(readiness["client_acceptance"])
        self.assertTrue(readiness["provider_configuration"])
        self.assertTrue(readiness["secure_credentials"])
        self.assertTrue(readiness["monitoring_logging"])

        self.assertIn("history", readiness)
        self.assertEqual(len(readiness["history"]), 5)

        self.assertEqual(
            readiness["history"][0]["field"],
            "qa_validation",
        )
        self.assertEqual(
            readiness["history"][-1]["field"],
            "monitoring_logging",
        )
        self.assertEqual(
            readiness["history"][0]["evidence"],
            "QA validation passed.",
        )


if __name__ == "__main__":
    unittest.main()
