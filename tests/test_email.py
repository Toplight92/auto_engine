"""Tests for local email preparation and optional SMTP delivery."""

import os
import unittest
from unittest.mock import patch

from app.tools.implementations.email import execute_email


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout, **kwargs):
        self.__class__.instances.append(self)
        self.host = host
        self.port = port
        self.timeout = timeout
        self.message = None
        self.started_tls = False
        self.logged_in = False
        self.closed = False

    def ehlo(self):
        return 250, b"ok"

    def starttls(self, context=None):
        self.started_tls = True
        return 220, b"ready"

    def login(self, username, password):
        self.logged_in = True
        return 235, b"ok"

    def send_message(self, message):
        self.message = message
        return {}

    def quit(self):
        self.closed = True
        return 221, b"bye"

    def close(self):
        self.closed = True


class EmailTests(unittest.TestCase):
    def test_prepare_email_is_a_real_local_operation(self):
        result = execute_email(
            operation="prepare",
            recipient="client@example.com",
            subject="Project Update",
            body="Your project is ready for review.",
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "prepared")
        self.assertFalse(result["provider_contacted"])

    def test_send_without_smtp_configuration_fails_without_claiming_delivery(self):
        with patch.dict(os.environ, {}, clear=True):
            result = execute_email(
                operation="send",
                recipient="client@example.com",
                subject="Report",
                body="Attached is your report.",
            )
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "provider_unconfigured")
        self.assertFalse(result["provider_contacted"])
        self.assertIn("no email was sent", result["error"])

    def test_send_uses_configured_smtp_and_reports_accepted_delivery(self):
        FakeSMTP.instances.clear()
        settings = {
            "AUTO_ENGINE_SMTP_HOST": "smtp.example.test",
            "AUTO_ENGINE_SMTP_PORT": "587",
            "AUTO_ENGINE_SMTP_USERNAME": "mailer",
            "AUTO_ENGINE_SMTP_PASSWORD": "secret",
            "AUTO_ENGINE_SMTP_FROM": "noreply@example.test",
            "AUTO_ENGINE_SMTP_STARTTLS": "true",
        }
        with patch.dict(os.environ, settings, clear=True):
            with patch(
                "app.tools.implementations.email.smtplib.SMTP",
                FakeSMTP,
            ):
                result = execute_email(
                    operation="send",
                    recipient="client@example.com",
                    subject="Report",
                    body="Your report is ready.",
                )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "sent")
        self.assertTrue(result["provider_contacted"])
        self.assertEqual(result["backend"], "smtp")
        self.assertEqual(len(FakeSMTP.instances), 1)
        connection = FakeSMTP.instances[-1]
        self.assertTrue(connection.started_tls)
        self.assertTrue(connection.logged_in)
        self.assertEqual(connection.message["To"], "client@example.com")
        self.assertNotIn("secret", str(result))

    def test_receive_is_not_claimed_as_supported_without_imap(self):
        result = execute_email(operation="receive", recipient="client@example.com")
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "unsupported")
        self.assertFalse(result["provider_contacted"])

    def test_send_requires_recipient(self):
        result = execute_email(operation="send", subject="Test", body="Hello")
        self.assertFalse(result["success"])
        self.assertIn("recipient", result["error"])

    def test_prepare_requires_subject(self):
        result = execute_email(operation="prepare", recipient="client@example.com", body="Hello")
        self.assertFalse(result["success"])
        self.assertIn("subject", result["error"])

    def test_prepare_requires_body(self):
        result = execute_email(operation="prepare", recipient="client@example.com", subject="Test")
        self.assertFalse(result["success"])
        self.assertIn("body", result["error"])

    def test_unsupported_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_email(operation="execute_python", recipient="client@example.com")


if __name__ == "__main__":
    unittest.main()
