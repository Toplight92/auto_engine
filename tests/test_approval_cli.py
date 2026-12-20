"""Tests for the local approval CLI client."""

import json
import os
import unittest
from unittest.mock import patch

from app.api import approval_cli


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


class ApprovalCLITests(unittest.TestCase):
    def test_list_uses_bearer_token_and_pending_filter(self):
        payload = {
            "requests": [
                {
                    "request_id": "abc123",
                    "action": "register_implementation",
                    "target": "reports_platform",
                    "version": "1.0.0",
                    "artifact_digest": "a" * 64,
                    "status": "pending",
                    "expires_at": "2030-01-01T00:00:00+00:00",
                }
            ]
        }
        with patch.dict(os.environ, {"AUTO_ENGINE_APPROVER_TOKEN": "cli-secret"}):
            with patch(
                "app.api.approval_cli.urlopen",
                return_value=FakeResponse(payload),
            ) as open_url:
                result = approval_cli.main(["list"])

        self.assertEqual(result, 0)
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:8765/approvals?status=pending")
        self.assertEqual(request.get_header("Authorization"), "Bearer cli-secret")
        self.assertEqual(open_url.call_args.kwargs["timeout"], 5)

    def test_approve_sends_decision_and_reason(self):
        payload = {
            "request": {
                "request_id": "abc123",
                "status": "approved",
            }
        }
        with patch.dict(os.environ, {"AUTO_ENGINE_APPROVER_TOKEN": "cli-secret"}):
            with patch(
                "app.api.approval_cli.urlopen",
                return_value=FakeResponse(payload),
            ) as open_url:
                result = approval_cli.main([
                    "approve",
                    "abc123",
                    "--reason",
                    "Reviewed the artifact.",
                ])

        self.assertEqual(result, 0)
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(
            json.loads(request.data.decode("utf-8")),
            {
                "decision": "approved",
                "reason": "Reviewed the artifact.",
            },
        )

    def test_reject_sends_rejected_decision(self):
        payload = {
            "request": {
                "request_id": "abc123",
                "status": "rejected",
            }
        }
        with patch.dict(os.environ, {"AUTO_ENGINE_APPROVER_TOKEN": "cli-secret"}):
            with patch(
                "app.api.approval_cli.urlopen",
                return_value=FakeResponse(payload),
            ) as open_url:
                result = approval_cli.main([
                    "reject",
                    "abc123",
                    "--reason",
                    "The requested access is excessive.",
                ])

        self.assertEqual(result, 0)
        request = open_url.call_args.args[0]
        self.assertEqual(
            json.loads(request.data.decode("utf-8"))["decision"],
            "rejected",
        )

    def test_register_sends_authenticated_empty_post(self):
        payload = {
            "registered": True,
            "tool_name": "reports_platform",
            "status": "enabled_requires_approval",
        }
        with patch.dict(os.environ, {"AUTO_ENGINE_APPROVER_TOKEN": "cli-secret"}):
            with patch(
                "app.api.approval_cli.urlopen",
                return_value=FakeResponse(payload),
            ) as open_url:
                result = approval_cli.main(["register", "abc123"])

        self.assertEqual(result, 0)
        request = open_url.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "http://127.0.0.1:8765/approvals/abc123/register",
        )
        self.assertEqual(request.get_method(), "POST")
        self.assertIsNone(request.data)
        self.assertEqual(request.get_header("Authorization"), "Bearer cli-secret")

    def test_missing_token_fails_without_network_request(self):
        environment = dict(os.environ)
        environment.pop("AUTO_ENGINE_APPROVER_TOKEN", None)
        with patch.dict(os.environ, environment, clear=True):
            with patch("app.api.approval_cli.urlopen") as open_url:
                result = approval_cli.main(["list"])

        self.assertEqual(result, 2)
        open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
