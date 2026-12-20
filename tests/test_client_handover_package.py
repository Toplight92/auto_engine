import json
import tempfile
import unittest
from pathlib import Path
from app.core.client_artifact_export import build_client_artifact_package, write_client_artifact_package
from app.core.client_handover import ClientHandoverEvidence, ClientHandoverManager
from app.core.client_handover_package import build_client_handover_package, write_client_handover_package
from app.core.models import Project
from app.core.storage_write_coordination import StorageWriteCoordinator
from app.memory.project_memory import ProjectMemory


class ClientHandoverPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.coordinator = StorageWriteCoordinator(self.root / "storage.lock")
        self.memory = ProjectMemory(base_dir=self.root / "memory")
        self.project = Project(project_id="CLIENT-42", client_name="Example Client",
                               title="Client automation", project_code="AE-2026-000042")
        artifact_package = build_client_artifact_package(
            project_id=self.project.project_id, project_code=self.project.project_code,
            client_name=self.project.client_name,
            outputs={"documentation": {"guide": "Run the client service."}},
        )
        self.artifact_dir = self.root / "artifacts"
        self.export = write_client_artifact_package(
            artifact_package, self.artifact_dir, write_coordinator=self.coordinator)
        evidence = ClientHandoverEvidence(
            artifact_export=self.export, qa_passed=True,
            client_acceptance_reference="acceptance-42",
            ownership_transfer_reference="account-invitation-42",
            delivery_mode="file_delivery", operations_guide_reference="operations-guide.md",
            limitations_acknowledged=True)
        ClientHandoverManager(self.memory).hand_over(self.project, evidence)

    def tearDown(self):
        self.temp.cleanup()

    def test_builds_package_from_verified_artifacts(self):
        package = build_client_handover_package(self.project)
        payload = package["payload"]
        self.assertEqual(payload["project"]["project_code"], "AE-2026-000042")
        self.assertEqual(payload["artifacts"]["status"], "verified")
        self.assertEqual(payload["artifacts"]["artifact_count"], 1)
        self.assertEqual(payload["independence"]["status"], "NOT_VERIFIED")
        self.assertIn("does not prove independent operation", package["files"]["CLIENT-HANDOVER.md"])
        self.assertNotIn("private detail", package["files"]["handover.json"])

    def test_only_matching_project_independence_evidence_is_included(self):
        self.project.agent_outputs["independence_verification"] = {
            "project_id": self.project.project_id, "project_code": self.project.project_code,
            "status": "INDEPENDENCE_VERIFIED", "verified": True,
            "verified_at": "2026-12-20T10:00:00+00:00",
            "checks": [{"name": "runtime_health", "passed": True, "details": "private detail"}],
        }
        package = build_client_handover_package(self.project)
        self.assertTrue(package["payload"]["independence"]["verified"])
        self.assertNotIn("private detail", package["files"]["handover.json"])

    def test_rejects_mismatched_artifact_identity(self):
        self.project.agent_outputs["client_handover"]["evidence"]["artifact_export"]["project_code"] = "AE-2026-999999"
        with self.assertRaisesRegex(ValueError, "Artifact export identity"):
            build_client_handover_package(self.project)

    def test_rejects_tampered_artifact_package(self):
        (self.artifact_dir / "documentation.json").write_text('{"changed": true}\n')
        with self.assertRaisesRegex(ValueError, "mismatch"):
            build_client_handover_package(self.project)

    def test_writes_atomically_and_refuses_overwrite(self):
        package = build_client_handover_package(self.project)
        destination = self.root / "handover"
        result = write_client_handover_package(package, destination, write_coordinator=self.coordinator)
        self.assertEqual(result["status"], "HANDOVER_PACKAGE_WRITTEN")
        self.assertFalse(result["independence_verified"])
        self.assertTrue((destination / "CLIENT-HANDOVER.md").is_file())
        saved = json.loads((destination / "handover.json").read_text())
        self.assertEqual(saved["project"]["project_id"], "CLIENT-42")
        with self.assertRaises(FileExistsError):
            write_client_handover_package(package, destination, write_coordinator=self.coordinator)

    def test_requires_recorded_handover(self):
        project = Project(project_id="NO-HANDOVER", project_code="AE-2026-000043")
        with self.assertRaisesRegex(ValueError, "successfully recorded"):
            build_client_handover_package(project)


if __name__ == "__main__":
    unittest.main()
