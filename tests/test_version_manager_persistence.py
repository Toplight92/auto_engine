"""Persistence tests for capability version metadata."""

import json
import tempfile
import unittest
from pathlib import Path

from app.upgrade.version_manager import VersionManager


class PersistentVersionManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.registry_path = Path(self.temp_dir.name) / "runtime" / "versions.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_versions_survive_manager_recreation(self):
        manager = VersionManager(storage_path=self.registry_path)
        record = manager.register(
            "payment_gateway",
            "1.2.0",
            status="security_verified",
            source="verified_provider",
            notes=["automated checks passed"],
            artifact_digest="a" * 64,
            artifact_path="/runtime/artifacts/payment_gateway/1.2.0",
        )

        reloaded = VersionManager(storage_path=self.registry_path)
        restored = reloaded.get_current("payment_gateway")

        self.assertIsNotNone(restored)
        self.assertEqual(restored.version, "1.2.0")
        self.assertEqual(restored.status, "security_verified")
        self.assertEqual(restored.artifact_digest, "a" * 64)
        self.assertEqual(restored.artifact_path, record.artifact_path)

    def test_status_updates_are_persisted(self):
        manager = VersionManager(storage_path=self.registry_path)
        manager.register("reporting", "0.1.0")
        self.assertTrue(
            manager.update_status("reporting", "0.1.0", "pending_human_approval")
        )

        reloaded = VersionManager(storage_path=self.registry_path)
        self.assertEqual(
            reloaded.get_current("reporting").status,
            "pending_human_approval",
        )

    def test_corrupt_registry_fails_closed(self):
        self.registry_path.parent.mkdir(parents=True)
        self.registry_path.write_text("{not-json", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "registry is invalid"):
            VersionManager(storage_path=self.registry_path)

    def test_invalid_artifact_digest_is_rejected(self):
        manager = VersionManager(storage_path=self.registry_path)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            manager.register(
                "reporting",
                "0.1.0",
                artifact_digest="not-a-digest",
            )

    def test_clear_is_persisted(self):
        manager = VersionManager(storage_path=self.registry_path)
        manager.register("reporting", "0.1.0")
        manager.clear()

        reloaded = VersionManager(storage_path=self.registry_path)
        self.assertEqual(reloaded.list_versions(), [])


if __name__ == "__main__":
    unittest.main()
