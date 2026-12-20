import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.core.client_handover import ClientHandoverEvidence, ClientHandoverManager
from app.core.external_independence_report import (
    ExternalIndependenceReportError,
    ExternalIndependenceReportImporter,
)
from app.core.models import Project
from app.core.independence_signatures import sign_report, verify_report_signature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.memory.project_memory import ProjectMemory


class ExternalIndependenceReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.memory = ProjectMemory(base_dir=Path(self.temp.name))
        self.project = Project(project_id="EXT-42", client_name="Example Client", project_code="AE-2026-000042")
        evidence = ClientHandoverEvidence(
            artifact_export={
                "status": "exported",
                "project_id": "EXT-42",
                "project_code": "AE-2026-000042",
                "artifact_count": 1,
                "manifest": "manifest.json",
            },
            qa_passed=True,
            client_acceptance_reference="acceptance-42",
            ownership_transfer_reference="handover-42",
            delivery_mode="hosted_application",
            operations_guide_reference="operations.pdf",
            limitations_acknowledged=True,
            deployment_status="DEPLOYMENT_HEALTHY",
            deployment_health_verified=True,
        )
        ClientHandoverManager(self.memory).hand_over(self.project, evidence)
        self.importer = ExternalIndependenceReportImporter(self.memory)
        self.signing_key = Ed25519PrivateKey.generate()
        self.private_key_pem = self.signing_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        self.public_key_pem = self.signing_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def tearDown(self):
        self.temp.cleanup()

    def report(self):
        return {
            "project_id": "EXT-42",
            "project_code": "AE-2026-000042",
            "handover_reference": self.project.agent_outputs["client_handover"]["handover_reference"],
            "runtime_id": "client-runtime-abc",
            "auto_engine_state": "stopped",
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "nonce": "nonce-value-at-least-16",
            "checks": [
                {"name": "runtime_health", "passed": True},
                {"name": "client_operation", "passed": True},
                {"name": "persistence_after_restart", "passed": True},
                {"name": "scheduled_work", "passed": True},
                {"name": "essential_integrations", "passed": True},
            ],
            "signature": "external-signature",
        }

    def test_valid_signed_report_marks_independence_verified(self):
        signed_report = sign_report(self.report(), self.private_key_pem)
        result = self.importer.import_report(
            self.project,
            signed_report,
            lambda report: verify_report_signature(report, self.public_key_pem),
        )
        self.assertTrue(result.verified)
        self.assertEqual(self.project.status, "independence_verified")
        saved = self.memory.load_project("EXT-42")
        self.assertTrue(saved["agent_outputs"]["independence_verification"]["external_report_imported"])

    def test_report_must_match_permanent_project_code(self):
        report = self.report()
        report["project_code"] = "AE-2026-999999"
        signed_report = sign_report(report, self.private_key_pem)
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(
                self.project,
                signed_report,
                lambda item: verify_report_signature(item, self.public_key_pem),
            )

    def test_invalid_signature_is_rejected(self):
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(self.project, self.report(), lambda report: False)

    def test_report_must_be_bound_to_handover_and_stopped_engine(self):
        report = self.report()
        report["handover_reference"] = "wrong-handover"
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(self.project, report, lambda _: True)
        report = self.report()
        report["auto_engine_state"] = "running"
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(self.project, report, lambda _: True)

    def test_missing_required_probe_blocks_report_import(self):
        report = self.report()
        report["checks"] = report["checks"][:-1]
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(self.project, report, lambda _: True)

    def test_failed_probe_records_not_verified(self):
        report = self.report()
        report["checks"][0]["passed"] = False
        result = self.importer.import_report(self.project, report, lambda _: True)
        self.assertFalse(result.verified)
        self.assertEqual(self.project.status, "handed_over")


    def test_failed_new_report_cannot_leave_old_verified_state(self):
        first = self.report()
        self.importer.import_report(self.project, first, lambda _: True)
        second = self.report()
        second["nonce"] = "another-unique-nonce-12345"
        second["checks"][0]["passed"] = False
        result = self.importer.import_report(self.project, second, lambda _: True)
        self.assertFalse(result.verified)
        self.assertEqual(self.project.status, "handed_over")

    def test_same_report_nonce_cannot_be_imported_twice(self):
        report = self.report()
        self.importer.import_report(self.project, report, lambda _: True)
        with self.assertRaises(ExternalIndependenceReportError):
            self.importer.import_report(self.project, report, lambda _: True)


if __name__ == "__main__":
    unittest.main()
