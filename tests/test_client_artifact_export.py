import hashlib
import json
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from app.core.storage_write_coordination import StorageWriteCoordinator

from app.core.client_artifact_export import (
    build_client_artifact_package,
    write_client_artifact_package,
    verify_client_artifact_package,
)


@dataclass
class SampleOutput:
    summary: str
    api_token: str


class ClientArtifactExportTests(unittest.TestCase):
    def test_package_contains_only_real_supported_outputs(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name="Example Client",
            outputs={
                "architecture": SampleOutput("A real design", "do-not-export"),
                "qa_plan": {"checks": ["one", "two"]},
                "documentation": None,
                "request": {"raw_request": "private intake text"},
                "checklist": ["not an artifact"],
            },
        )
        self.assertEqual(
            set(package["files"]),
            {"architecture.json", "qa-plan.json"},
        )
        architecture = json.loads(package["files"]["architecture.json"])
        self.assertEqual(architecture["summary"], "A real design")
        self.assertEqual(architecture["api_token"], "[REDACTED]")
        self.assertNotIn("private intake text", str(package["files"]))
        self.assertFalse(package["production_ready"])

    def test_permanent_project_code_is_required(self):
        with self.assertRaisesRegex(ValueError, "permanent project_code"):
            build_client_artifact_package(
                project_id="CLIENT-42",
                client_name=None,
                outputs={"qa_plan": {"passed": True}},
            )

    def test_empty_outputs_are_rejected(self):
        with self.assertRaises(ValueError):
            build_client_artifact_package(
                project_id="CLIENT-42",
                project_code="AE-2026-000042",
                client_name=None,
                outputs={"architecture": None, "documentation": False},
            )

    def test_export_writes_manifest_with_sizes_and_checksums(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name="Example Client",
            outputs={"qa_plan": {"passed": True}},
        )
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "client-package"
            coordinator = StorageWriteCoordinator(Path(temp) / "storage.lock")
            result = write_client_artifact_package(
                package, destination, write_coordinator=coordinator
            )
            self.assertEqual(result["status"], "exported")
            self.assertEqual(result["artifact_count"], 1)
            self.assertEqual(result["integrity_verification"]["status"], "verified")
            self.assertEqual(result["project_code"], "AE-2026-000042")
            self.assertEqual(verify_client_artifact_package(destination)["status"], "verified")
            self.assertEqual(
                verify_client_artifact_package(destination)["project_code"],
                "AE-2026-000042",
            )
            manifest = json.loads((destination / "manifest.json").read_text())
            artifact = destination / "qa-plan.json"
            self.assertEqual(
                manifest["files"][0]["sha256"],
                hashlib.sha256(artifact.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                manifest["files"][0]["size_bytes"],
                artifact.stat().st_size,
            )

    def test_existing_destination_is_never_overwritten(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name=None,
            outputs={"qa_plan": {"passed": True}},
        )
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "existing"
            destination.mkdir()
            marker = destination / "keep.txt"
            marker.write_text("keep")
            coordinator = StorageWriteCoordinator(Path(temp) / "storage.lock")
            with self.assertRaises(FileExistsError):
                write_client_artifact_package(
                    package, destination, write_coordinator=coordinator
                )
            self.assertEqual(marker.read_text(), "keep")

    def test_unsafe_project_id_is_rejected(self):
        with self.assertRaises(ValueError):
            build_client_artifact_package(
                project_id="///",
                project_code="AE-2026-000042",
                client_name=None,
                outputs={"qa_plan": {"passed": True}},
            )


    def test_cleaned_records_are_exported_as_formula_safe_csv(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name="Example Client",
            outputs={
                "qa_plan": {"passed": True},
                "analysis_records": [
                    {"customer": "Lagos", "amount": 100},
                    {"customer": "=HYPERLINK(1)", "amount": -25},
                ],
            },
        )
        self.assertIn("cleaned-data.csv", package["files"])
        self.assertIn("'=HYPERLINK(1)", package["files"]["cleaned-data.csv"])

    def test_cleaned_records_must_be_tabular(self):
        with self.assertRaises(ValueError):
            build_client_artifact_package(
                project_id="CLIENT-42",
                project_code="AE-2026-000042",
                client_name=None,
                outputs={
                    "qa_plan": {"passed": True},
                    "analysis_records": [{"valid": 1}, "not a row"],
                },
            )


    def test_verifier_rejects_modified_artifact_bytes(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name=None,
            outputs={"qa_plan": {"passed": True}},
        )
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "client-package"
            coordinator = StorageWriteCoordinator(Path(temp) / "storage.lock")
            write_client_artifact_package(
                package, destination, write_coordinator=coordinator
            )
            (destination / "qa-plan.json").write_text('{"passed": false}\\n')
            with self.assertRaisesRegex(ValueError, "size mismatch|checksum mismatch"):
                verify_client_artifact_package(destination)

    def test_verifier_rejects_unexpected_files(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name=None,
            outputs={"qa_plan": {"passed": True}},
        )
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "client-package"
            coordinator = StorageWriteCoordinator(Path(temp) / "storage.lock")
            write_client_artifact_package(
                package, destination, write_coordinator=coordinator
            )
            (destination / "unlisted.txt").write_text("unexpected")
            with self.assertRaisesRegex(ValueError, "unexpected directory entries"):
                verify_client_artifact_package(destination)

    def test_writer_rejects_manifest_as_an_artifact_name(self):
        package = build_client_artifact_package(
            project_id="CLIENT-42",
            project_code="AE-2026-000042",
            client_name=None,
            outputs={"qa_plan": {"passed": True}},
        )
        package["files"]["manifest.json"] = "{}\\n"
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "client-package"
            coordinator = StorageWriteCoordinator(Path(temp) / "storage.lock")
            with self.assertRaisesRegex(ValueError, "unsafe artifact entry"):
                write_client_artifact_package(
                    package, destination, write_coordinator=coordinator
                )
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
