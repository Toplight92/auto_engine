"""Tests for durable, integrity-checked capability artifact snapshots."""

import tempfile
import unittest
from pathlib import Path

from app.upgrade.artifact_store import ArtifactStore


class ArtifactStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "adapter.py").write_text(
            "def connect():\n    return True\n",
            encoding="utf-8",
        )
        self.store = ArtifactStore(self.root / "store")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_snapshot_is_durable_and_verifiable(self):
        snapshot = self.store.snapshot(
            "payment_gateway",
            "0.1.0",
            self.source,
        )

        verified = self.store.verify_snapshot("payment_gateway", "0.1.0")

        self.assertEqual(snapshot.digest, verified.digest)
        self.assertEqual(snapshot.file_count, 1)
        self.assertEqual(verified.total_bytes, len(
            (self.source / "adapter.py").read_bytes()
        ))
        self.assertEqual(
            [item.version for item in self.store.list_snapshots("payment_gateway")],
            ["0.1.0"],
        )

    def test_snapshot_is_immutable_for_a_registered_version(self):
        first = self.store.snapshot("payment_gateway", "0.1.0", self.source)
        same = self.store.snapshot("payment_gateway", "0.1.0", self.source)
        self.assertEqual(first.digest, same.digest)

        (self.source / "adapter.py").write_text(
            "def connect():\n    return False\n",
            encoding="utf-8",
        )
        with self.assertRaises(FileExistsError):
            self.store.snapshot("payment_gateway", "0.1.0", self.source)

    def test_tampered_snapshot_fails_integrity_verification(self):
        snapshot = self.store.snapshot("payment_gateway", "0.1.0", self.source)
        Path(snapshot.path, "adapter.py").write_text(
            "changed after snapshot",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "integrity"):
            self.store.verify_snapshot("payment_gateway", "0.1.0")

    def test_rollback_creates_staging_copy_but_does_not_activate(self):
        self.store.snapshot("payment_gateway", "0.1.0", self.source)

        rollback = self.store.prepare_rollback("payment_gateway", "0.1.0")
        staged_artifact = Path(rollback.staging_path)

        self.assertEqual(rollback.status, "pending_human_approval")
        self.assertTrue((staged_artifact / "adapter.py").is_file())
        self.assertFalse((staged_artifact / "rollback_request.json").exists())
        self.assertTrue(
            (staged_artifact.parent / "rollback_request.json").is_file()
        )
        self.assertEqual(
            (staged_artifact / "adapter.py").read_bytes(),
            (self.source / "adapter.py").read_bytes(),
        )

    def test_rejects_unsafe_capability_and_version_names(self):
        with self.assertRaises(ValueError):
            self.store.snapshot("../outside", "0.1.0", self.source)
        with self.assertRaises(ValueError):
            self.store.snapshot("payment_gateway", "../latest", self.source)

    def test_rejects_symbolic_links_in_artifact(self):
        linked_file = self.source / "linked.py"
        try:
            linked_file.symlink_to(self.source / "adapter.py")
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links are unavailable on this platform.")

        with self.assertRaisesRegex(ValueError, "symbolic-link"):
            self.store.snapshot("payment_gateway", "0.1.0", self.source)

    def test_rejects_source_inside_artifact_store(self):
        nested_source = self.store.base_dir / "nested-source"
        nested_source.mkdir(parents=True)
        (nested_source / "module.py").write_text("pass\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "must be separate"):
            self.store.snapshot("payment_gateway", "0.1.0", nested_source)


if __name__ == "__main__":
    unittest.main()
