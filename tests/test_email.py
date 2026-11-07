"""Tests for the safe email implementation."""

import unittest

from app.tools.implementations.email import execute_email


class EmailTests(unittest.TestCase):
    """Verify deterministic local email processing."""

    def test_prepare_email(self):
        result = execute_email(
            operation="prepare",
            recipient="client@example.com",
            subject="Project Update",
            body="Your project is ready for review.",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "simulated")
        self.assertFalse(result["provider_contacted"])

    def test_send_email_is_local_reference_only(self):
        result = execute_email(
            operation="send",
            recipient="client@example.com",
            subject="Report",
            body="Attached is your report.",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["operation"], "send")
        self.assertFalse(result["provider_contacted"])

    def test_receive_email(self):
        result = execute_email(
            operation="receive",
            recipient="client@example.com",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["operation"], "receive")
        self.assertFalse(result["provider_contacted"])

    def test_send_requires_recipient(self):
        result = execute_email(
            operation="send",
            subject="Test",
            body="Hello",
        )

        self.assertFalse(result["success"])
        self.assertIn("recipient", result["error"])

    def test_prepare_requires_subject(self):
        result = execute_email(
            operation="prepare",
            recipient="client@example.com",
            body="Hello",
        )

        self.assertFalse(result["success"])
        self.assertIn("subject", result["error"])

    def test_prepare_requires_body(self):
        result = execute_email(
            operation="prepare",
            recipient="client@example.com",
            subject="Test",
        )

        self.assertFalse(result["success"])
        self.assertIn("body", result["error"])

    def test_unsupported_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_email(
                operation="execute_python",
                recipient="client@example.com",
            )


if __name__ == "__main__":
    unittest.main()
