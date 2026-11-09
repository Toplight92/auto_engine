"""Tests for running approved artifacts outside the Auto Engine host process."""

import json
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.tools.executor import ImplementationApproval, ToolApproval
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
    def test_external_requests_use_the_mounted_host_broker_socket(self, _which, mock_run):
        class FakeBroker:
            def __init__(self):
                self.calls = []

            def handle(self, action, *, write_authorized=False, **params):
                self.calls.append((action, write_authorized, params))
                return {"status_code": 200, "body": "broker response"}

        broker = FakeBroker()
        self.implementation.execution_broker = broker

        def fake_run(command, **kwargs):
            if command[1] == "image":
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            mount = next(
                item for item in command
                if item.startswith("type=bind,source=")
                and item.endswith("target=/run/auto_engine_broker")
            )
            directory = mount.split("source=", 1)[1].split(",target=", 1)[0]
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(str(Path(directory) / "broker.sock"))
            stream = client.makefile("rwb")
            stream.write(
                json.dumps({
                    "action": "http_request",
                    "params": {
                        "method": "GET",
                        "url": "https://api.example.com/v1/items",
                    },
                }).encode("utf-8") + b"\n"
            )
            stream.flush()
            reply = json.loads(stream.readline().decode("utf-8"))
            stream.close()
            client.close()
            self.assertTrue(reply["ok"])
            return SimpleNamespace(
                returncode=0,
                stdout='{"ok": true, "result": {"value": 42}}',
                stderr="",
            )

        mock_run.side_effect = fake_run
        result = self.implementation(value=42)

        self.assertEqual(result, {"value": 42})
        self.assertEqual(len(broker.calls), 1)
        self.assertEqual(broker.calls[0][0], "http_request")
        self.assertFalse(broker.calls[0][1])
        self.assertEqual(
            broker.calls[0][2]["url"],
            "https://api.example.com/v1/items",
        )
        command = mock_run.call_args.args[0]
        self.assertIn("--network=none", command)
        self.assertTrue(
            any(item.endswith("target=/run/auto_engine_broker") for item in command)
        )

    @patch("app.upgrade.sandboxed_implementation.subprocess.run")
    @patch("app.upgrade.sandboxed_implementation.shutil.which", return_value="/usr/bin/docker")
    def test_external_write_broker_requires_a_per_execution_tool_approval(self, _which, mock_run):
        class FakeBroker:
            def __init__(self):
                self.write_authorizations = []

            def handle(self, action, *, write_authorized=False, **params):
                self.write_authorizations.append(write_authorized)
                return {"status_code": 200}

        broker = FakeBroker()
        self.implementation.execution_broker = broker
        def fake_run(command, **kwargs):
            if command[1] == "image":
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            mount = next(
                item for item in command
                if item.startswith("type=bind,source=")
                and item.endswith("target=/run/auto_engine_broker")
            )
            directory = mount.split("source=", 1)[1].split(",target=", 1)[0]
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(str(Path(directory) / "broker.sock"))
            stream = client.makefile("rwb")
            stream.write(
                json.dumps({
                    "action": "http_request",
                    "params": {
                        "method": "POST",
                        "url": "https://api.example.com/v1/items",
                        "body": "{}",
                    },
                }).encode("utf-8") + b"\n"
            )
            stream.flush()
            reply = json.loads(stream.readline().decode("utf-8"))
            stream.close()
            client.close()
            self.assertTrue(reply["ok"])
            return SimpleNamespace(
                returncode=0,
                stdout='{"ok": true, "result": {}}',
                stderr="",
            )
        mock_run.side_effect = fake_run
        approval = ToolApproval(
            tool_name="reporting_platform",
            status="approved",
            approved_by="admin",
            scope="execute",
            reason="Approved this execution.",
        )

        self.implementation(execution_approval=approval)

        self.assertEqual(broker.write_authorizations, [True])

    @patch("app.upgrade.sandboxed_implementation.subprocess.run")
    @patch("app.upgrade.sandboxed_implementation.shutil.which", return_value="/usr/bin/docker")
    def test_registration_approval_does_not_authorize_external_writes(self, _which, mock_run):
        class FakeBroker:
            def __init__(self):
                self.write_authorizations = []

            def handle(self, action, *, write_authorized=False, **params):
                self.write_authorizations.append(write_authorized)
                return {"status_code": 200}

        broker = FakeBroker()
        self.implementation.execution_broker = broker
        def fake_run(command, **kwargs):
            if command[1] == "image":
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            mount = next(
                item for item in command
                if item.startswith("type=bind,source=")
                and item.endswith("target=/run/auto_engine_broker")
            )
            directory = mount.split("source=", 1)[1].split(",target=", 1)[0]
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(str(Path(directory) / "broker.sock"))
            stream = client.makefile("rwb")
            stream.write(
                json.dumps({
                    "action": "http_request",
                    "params": {
                        "method": "POST",
                        "url": "https://api.example.com/v1/items",
                        "body": "{}",
                    },
                }).encode("utf-8") + b"\n"
            )
            stream.flush()
            reply = json.loads(stream.readline().decode("utf-8"))
            stream.close()
            client.close()
            self.assertTrue(reply["ok"])
            return SimpleNamespace(
                returncode=0,
                stdout='{"ok": true, "result": {}}',
                stderr="",
            )
        mock_run.side_effect = fake_run
        registration_approval = ImplementationApproval(
            tool_name="reporting_platform",
            status="approved",
            approved_by="admin",
            scope="register",
            approval_request_id=self.request.request_id,
            version="1.0.0",
            artifact_digest=self.snapshot.digest,
        )

        self.implementation(execution_approval=registration_approval)

        self.assertEqual(broker.write_authorizations, [False])

    def test_broker_enforces_per_invocation_request_limit(self):
        class FakeBroker:
            def __init__(self):
                self.calls = 0

            def handle(self, action, *, write_authorized=False, **params):
                self.calls += 1
                return {"call": self.calls}

        broker = FakeBroker()
        self.implementation.execution_broker = broker
        context = self.implementation._start_broker_server(write_authorized=False)
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(Path(context[3]) / "broker.sock"))
            stream = client.makefile("rwb")
            replies = []
            for _ in range(self.implementation.MAX_BROKER_REQUESTS + 1):
                stream.write(
                    json.dumps({
                        "action": "http_request",
                        "params": {"method": "GET", "url": "https://api.example.com/v1/items/42"},
                    }).encode("utf-8") + b"\\n"
                )
                stream.flush()
                replies.append(json.loads(stream.readline().decode("utf-8")))
            stream.close()
            self.assertTrue(all(item["ok"] for item in replies[:-1]))
            self.assertFalse(replies[-1]["ok"])
            self.assertEqual(broker.calls, self.implementation.MAX_BROKER_REQUESTS)
        finally:
            client.close()
            self.implementation._stop_broker_server(context)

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
