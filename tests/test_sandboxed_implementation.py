"""Tests for running approved artifacts outside the Auto Engine host process."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.upgrade.approval_manager import ApprovalManager
from app.upgrade.artifact_store import ArtifactStore
from app.upgrade.sandboxed_implementation import SandboxedArtifactImplementation


class SandboxedArtifactImplementationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "auto_engine_entrypoint.py").write_text(
            "def handle(value):\n    return {'value': value}\n",
            encoding="utf-8",
        )
        self.store = ArtifactStore(self.root / "store")
        self.snapshot = self.store.snapshot(
            "reporting",
            "1.0.0",
            self.source,
        )
        self.approvals = ApprovalManager(
            self.root / "approvals.json",
            approver_token="test-secret",
            approver_id="admin",
        )
        self.request = self.approvals.create_request(
            action="register_implementation",
            target="reporting_platform",
            version="1.0.0",
            artifact_digest=self.snapshot.digest,
            requested_by="test",
        )
        self.approvals.decide(
            self.request.request_id,
            decision="approved",
            decided_by="admin",
            reason="Reviewed the exact snapshot.",
            approver_token="test-secret",
        )
        self.implementation = SandboxedArtifactImplementation(
            tool_name="reporting_platform",
            capability="reporting",
            version="1.0.0",
            artifact_digest=self.snapshot.digest,
            approval_request_id=self.request.request_id,
            image="python:3.12-slim@sha256:" + ("a" * 64),
            artifact_store=self.store,
            approval_manager=self.approvals,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("app.upgrade.sandboxed_implementation.subprocess.run")
    @patch("app.upgrade.sandboxed_implementation.shutil.which", return_value="/usr/bin/docker")
    def test_runs_approved_entrypoint_inside_restricted_container(self, _which, mock_run):
        mock_run.side_effect = [
            SimpleNamespace(returncode=0, stdout="", stderr=""),
            SimpleNamespace(
                returncode=0,
                stdout='{"ok": true, "result": {"value": 42}}',
                stderr="",
            ),
        ]

        result = self.implementation(value=42)

        self.assertEqual(result, {"value": 42})
        command = mock_run.call_args.args[0]
        self.assertIn("-i", command)
        self.assertIn("--network=none", command)
        self.assertIn("--read-only", command)
        self.assertIn("--cap-drop=ALL", command)
        self.assertIn("--security-opt=no-new-privileges:true", command)
        self.assertIn("--pull=never", command)
        self.assertTrue(any("readonly" in item for item in command))
        self.assertIn("-I", command)
        self.assertEqual(mock_run.call_args.kwargs["input"], '{"kwargs":{"value":42}}')

    @patch("app.upgrade.sandboxed_implementation.subprocess.run")
    @patch("app.upgrade.sandboxed_implementation.shutil.which", return_value="/usr/bin/docker")
    def test_tampered_snapshot_is_rejected_before_docker(self, _which, mock_run):
        Path(self.snapshot.path, "auto_engine_entrypoint.py").write_text(
            "def handle(value):\n    return False\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "integrity"):
            self.implementation(value=1)

        mock_run.assert_not_called()

    @patch("app.upgrade.sandboxed_implementation.subprocess.run")
    @patch("app.upgrade.sandboxed_implementation.shutil.which", return_value="/usr/bin/docker")
    def test_pending_approval_cannot_execute(self, _which, mock_run):
        pending_manager = ApprovalManager(
            self.root / "pending.json",
            approver_token="test-secret",
            approver_id="admin",
        )
        pending = pending_manager.create_request(
            action="register_implementation",
            target="reporting_platform",
            version="1.0.0",
            artifact_digest=self.snapshot.digest,
        )
        implementation = SandboxedArtifactImplementation(
            tool_name="reporting_platform",
            capability="reporting",
            version="1.0.0",
            artifact_digest=self.snapshot.digest,
            approval_request_id=pending.request_id,
            image="python:3.12-slim@sha256:" + ("a" * 64),
            artifact_store=self.store,
            approval_manager=pending_manager,
        )

        with self.assertRaises(PermissionError):
            implementation(value=1)

        mock_run.assert_not_called()

    def test_rejects_unpinned_runtime_image(self):
        with self.assertRaisesRegex(ValueError, "pinned"):
            SandboxedArtifactImplementation(
                tool_name="reporting_platform",
                capability="reporting",
                version="1.0.0",
                artifact_digest=self.snapshot.digest,
                approval_request_id=self.request.request_id,
                image="python:latest",
                artifact_store=self.store,
                approval_manager=self.approvals,
            )


if __name__ == "__main__":
    unittest.main()
