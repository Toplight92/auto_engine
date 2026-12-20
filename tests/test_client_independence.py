import tempfile
import unittest
from pathlib import Path

from app.core.client_handover import ClientHandoverEvidence, ClientHandoverManager
from app.core.client_independence import (
    ClientIndependenceVerifier,
    IndependenceProbe,
)
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class FakeRuntimeAdapter:
    def __init__(self, failed=None):
        self.failed = set(failed or [])
        self.calls = []

    def _probe(self, name):
        self.calls.append(name)
        return IndependenceProbe(name, name not in self.failed, "test probe")

    def auto_engine_disconnected(self, project):
        return self._probe("auto_engine_disconnected")

    def runtime_health(self, project):
        return self._probe("runtime_health")

    def client_operation(self, project):
        return self._probe("client_operation")

    def persistence_after_restart(self, project):
        return self._probe("persistence_after_restart")

    def scheduled_work(self, project):
        return self._probe("scheduled_work")

    def essential_integrations(self, project):
        return self._probe("essential_integrations")


class ClientIndependenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(base_dir=Path(self.temp.name))
        self.project = Project(project_id="CLIENT-42", client_name="Example Client", project_code="AE-2026-000042")
        evidence = ClientHandoverEvidence(
            artifact_export={
                "status": "exported",
                "project_id": "CLIENT-42",
                "project_code": "AE-2026-000042",
                "artifact_count": 1,
                "manifest": "manifest.json",
            },
            qa_passed=True,
            client_acceptance_reference="acceptance-1",
            ownership_transfer_reference="ownership-1",
            delivery_mode="hosted_application",
            operations_guide_reference="operations.pdf",
            limitations_acknowledged=True,
            deployment_status="DEPLOYMENT_HEALTHY",
            deployment_health_verified=True,
        )
        ClientHandoverManager(self.memory).hand_over(self.project, evidence)

    def tearDown(self):
        self.temp.cleanup()

    def test_all_required_checks_pass_before_independence_is_claimed(self):
        adapter = FakeRuntimeAdapter()
        result = ClientIndependenceVerifier(adapter, self.memory).verify(self.project)
        self.assertTrue(result.verified)
        self.assertEqual(result.status, "INDEPENDENCE_VERIFIED")
        self.assertEqual(len(result.checks), 6)
        self.assertEqual(self.project.status, "independence_verified")
        saved = self.memory.load_project("CLIENT-42")
        self.assertEqual(saved["status"], "independence_verified")
        self.assertTrue(saved["agent_outputs"]["independence_verification"]["verified"])

    def test_any_failed_probe_blocks_independence_claim(self):
        adapter = FakeRuntimeAdapter(failed={"auto_engine_disconnected"})
        result = ClientIndependenceVerifier(adapter, self.memory).verify(self.project)
        self.assertFalse(result.verified)
        self.assertEqual(result.status, "INDEPENDENCE_NOT_VERIFIED")
        self.assertEqual(self.project.status, "handed_over")
        self.assertTrue(result.blockers)
        self.assertEqual(adapter.calls, ["auto_engine_disconnected"])

    def test_probe_exception_is_recorded_as_unavailable(self):
        class BrokenAdapter(FakeRuntimeAdapter):
            def runtime_health(self, project):
                raise TimeoutError("internal details must not be persisted")
        result = ClientIndependenceVerifier(BrokenAdapter(), self.memory).verify(self.project)
        self.assertFalse(result.verified)
        health = next(x for x in result.checks if x.name == "runtime_health")
        self.assertFalse(health.passed)
        self.assertIn("TimeoutError", health.details)
        self.assertNotIn("internal details", str(self.project.agent_outputs))

    def test_file_delivery_skips_hosted_runtime_specific_probes(self):
        self.project.agent_outputs["client_handover"]["evidence"]["delivery_mode"] = "file_delivery"
        adapter = FakeRuntimeAdapter()
        result = ClientIndependenceVerifier(adapter, self.memory).verify(self.project)
        self.assertTrue(result.verified)
        self.assertEqual(len(result.checks), 4)
        self.assertNotIn("scheduled_work", adapter.calls)
        self.assertNotIn("essential_integrations", adapter.calls)

    def test_unhanded_project_cannot_be_independence_tested(self):
        project = Project(project_id="NEW-PROJECT")
        with self.assertRaises(ValueError):
            ClientIndependenceVerifier(FakeRuntimeAdapter(), self.memory).verify(project)


if __name__ == "__main__":
    unittest.main()
