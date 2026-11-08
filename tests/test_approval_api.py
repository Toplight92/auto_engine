"""Integration tests for the authenticated loopback approval API."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from app.api.approval_server import create_approval_server
from app.upgrade.approval_manager import ApprovalManager


class ApprovalAPITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.manager = ApprovalManager(
            Path(self.temp_dir.name) / "approvals.json",
            approver_token="api-test-secret",
            approver_id="admin",
        )
        self.request = self.manager.create_request(
            action="register_implementation",
            target="reports_platform",
            version="1.0.0",
            artifact_digest="e" * 64,
            requested_by="test",
        )
        self.server = create_approval_server(
            "127.0.0.1",
            0,
            manager=self.manager,
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True,
        )
        self.thread.start()
        self.connection = http.client.HTTPConnection(
            "127.0.0.1",
            self.server.server_port,
            timeout=3,
        )

    def tearDown(self):
        self.connection.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temp_dir.cleanup()

    def _request(self, method, path, *, token=None, body=None, headers=None):
        request_headers = dict(headers or {})
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            request_headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        self.connection.request(
            method,
            path,
            body=body,
            headers=request_headers,
        )
        response = self.connection.getresponse()
        raw = response.read()
        return response.status, json.loads(raw.decode("utf-8"))

    def test_health_endpoint_is_public_and_minimal(self):
        status, payload = self._request("GET", "/health")

        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True, "service": "approval_api"})

    def test_approval_listing_requires_bearer_authentication(self):
        status, _ = self._request("GET", "/approvals")
        self.assertEqual(status, 401)

        status, payload = self._request(
            "GET",
            "/approvals?status=pending",
            token="api-test-secret",
        )

        self.assertEqual(status, 200)
        self.assertEqual(len(payload["requests"]), 1)
        self.assertEqual(
            payload["requests"][0]["request_id"],
            self.request.request_id,
        )
        self.assertNotIn("signature", payload["requests"][0])
        self.assertNotIn("api-test-secret", json.dumps(payload))

    def test_decision_requires_authenticated_operator_and_records_decision(self):
        body = {"decision": "approved", "reason": "Reviewed exact artifact."}
        status, _ = self._request(
            "POST",
            f"/approvals/{self.request.request_id}/decision",
            body=body,
        )
        self.assertEqual(status, 401)

        status, payload = self._request(
            "POST",
            f"/approvals/{self.request.request_id}/decision",
            token="api-test-secret",
            body=body,
        )

        self.assertEqual(status, 200)
        self.assertEqual(payload["request"]["status"], "approved")
        self.assertEqual(payload["request"]["decided_by"], "admin")
        self.assertEqual(
            self.manager.get_request(self.request.request_id).status,
            "approved",
        )

    def test_oversized_request_body_is_rejected(self):
        status, payload = self._request(
            "POST",
            f"/approvals/{self.request.request_id}/decision",
            token="api-test-secret",
            headers={
                "Content-Type": "application/json",
                "Content-Length": "9000",
            },
        )

        self.assertEqual(status, 413)
        self.assertIn("size", payload["error"])

    def test_non_loopback_bind_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "loopback"):
            create_approval_server(
                "0.0.0.0",
                8765,
                manager=self.manager,
            )


if __name__ == "__main__":
    unittest.main()
