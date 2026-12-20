import tempfile
import unittest
from pathlib import Path

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import (
    build_client_runtime_package,
    verify_client_runtime_package,
    write_client_runtime_package,
)
from app.memory.project_memory import ProjectMemory


class ClientRuntimePackageExportTests(unittest.TestCase):
    def make_package(self):
        manifest = build_client_runtime_manifest(
            project_id="export-project-42",
            project_code="AE-2026-000042",
            client_name="Example Client",
            required_capabilities=["workflow_engine"],
        )
        return build_client_runtime_package(manifest)

    def test_export_writes_manifest_and_verifies_all_files(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            package = self.make_package()
            destination = root_path / "exports" / "client-runtime"

            result = write_client_runtime_package(
                package,
                destination,
                write_coordinator=memory.write_coordinator,
            )

            self.assertEqual(result["status"], "exported")
            self.assertEqual(result["project_code"], "AE-2026-000042")
            self.assertTrue((destination / "manifest.json").is_file())
            self.assertTrue((destination / ".env.example").is_file())
            self.assertEqual(
                verify_client_runtime_package(destination)["status"],
                "verified",
            )
            with self.assertRaises(FileExistsError):
                write_client_runtime_package(
                    package,
                    destination,
                    write_coordinator=memory.write_coordinator,
                )

    def test_verifier_detects_modified_runtime_file(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            destination = root_path / "runtime"
            write_client_runtime_package(
                self.make_package(),
                destination,
                write_coordinator=memory.write_coordinator,
            )
            (destination / "app.py").write_text("# modified\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_client_runtime_package(destination)

    def test_writer_rejects_unsafe_file_names(self):
        with tempfile.TemporaryDirectory() as root:
            root_path = Path(root)
            memory = ProjectMemory(base_dir=root_path / "store")
            package = self.make_package()
            package["files"]["../outside.py"] = "bad"
            destination = root_path / "runtime"
            with self.assertRaises(ValueError):
                write_client_runtime_package(
                    package,
                    destination,
                    write_coordinator=memory.write_coordinator,
                )
            self.assertFalse(destination.exists())
            self.assertFalse((root_path / "outside.py").exists())

    def test_writer_requires_shared_write_coordinator(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(RuntimeError):
                write_client_runtime_package(
                    self.make_package(),
                    Path(root) / "runtime",
                    write_coordinator=None,
                )


if __name__ == "__main__":
    unittest.main()
