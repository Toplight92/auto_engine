"""Security and regression tests for the controlled HTTP API tool."""

import unittest
from unittest.mock import MagicMock, patch

from urllib.error import HTTPError

from app.tools.implementations.http_api import (
    _validate_destination,
    http_api,
)


class HttpApiSecurityTests(unittest.TestCase):
    """Verify outbound HTTP destinations are restricted safely."""

    def test_empty_url_is_rejected(self):
        with self.assertRaises(ValueError):
            http_api("")

    def test_non_http_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            http_api("file:///etc/passwd")

    def test_localhost_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://localhost:8080")

    def test_loopback_ipv4_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://127.0.0.1:8080")

    def test_loopback_ipv6_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://[::1]:8080")

    def test_private_ipv4_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://192.168.1.10")

    def test_private_10_network_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://10.0.0.10")

    def test_private_172_network_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://172.16.0.10")

    def test_link_local_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://169.254.10.20")

    def test_cloud_metadata_ip_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination(
                "http://169.254.169.254/latest/meta-data"
            )

    def test_blocked_metadata_hostname_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("http://metadata.google.internal")

    def test_embedded_username_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("https://user@example.com")

    def test_embedded_password_is_rejected(self):
        with self.assertRaises(ValueError):
            _validate_destination("https://user:password@example.com")

    def test_dns_hostname_resolving_to_private_ip_is_rejected(self):
        fake_addresses = [
            (
                2,
                1,
                6,
                "",
                ("192.168.1.50", 443),
            )
        ]

        with patch(
            "app.tools.implementations.http_api.socket.getaddrinfo",
            return_value=fake_addresses,
        ):
            with self.assertRaises(ValueError):
                _validate_destination("https://example.com")

    def test_safe_hostname_with_public_ip_is_allowed(self):
        fake_addresses = [
            (
                2,
                1,
                6,
                "",
                ("93.184.216.34", 443),
            )
        ]

        with patch(
            "app.tools.implementations.http_api.socket.getaddrinfo",
            return_value=fake_addresses,
        ):
            _validate_destination("https://example.com")

    def test_invalid_method_is_rejected(self):
        with self.assertRaises(ValueError):
            http_api("https://example.com", method="TRACE")

    def test_invalid_timeout_is_rejected(self):
        with self.assertRaises(ValueError):
            http_api("https://example.com", timeout=0)

    def test_redirect_to_private_destination_is_rejected(self):
        redirect = HTTPError(
            "https://example.com",
            302,
            "Found",
            {"Location": "http://127.0.0.1:8080"},
            None,
        )

        with patch(
            "app.tools.implementations.http_api._HTTP_OPENER.open",
            side_effect=redirect,
        ):
            with patch(
                "app.tools.implementations.http_api._validate_destination"
            ) as validate:
                validate.side_effect = [
                    None,
                    ValueError("HTTP destination is not allowed."),
                ]

                with self.assertRaisesRegex(
                    ValueError,
                    "HTTP destination is not allowed.",
                ):
                    http_api("https://example.com")

    def test_redirect_limit_is_enforced(self):
        redirect = HTTPError(
            "https://example.com",
            302,
            "Found",
            {"Location": "https://example.com/next"},
            None,
        )

        with patch(
            "app.tools.implementations.http_api._HTTP_OPENER.open",
            side_effect=redirect,
        ):
            result = http_api("https://example.com")

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "Maximum HTTP redirect limit exceeded.",
        )

    def test_successful_request_returns_response(self):
        response = MagicMock()
        response.status = 200
        response.headers.items.return_value = [
            ("Content-Type", "application/json")
        ]
        response.read.return_value = b'{"ok": true}'
        response.__enter__.return_value = response
        response.__exit__.return_value = False

        with patch(
            "app.tools.implementations.http_api._HTTP_OPENER.open",
            return_value=response,
        ):
            with patch(
                "app.tools.implementations.http_api._validate_destination"
            ):
                result = http_api("https://example.com")

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(result["body"], '{"ok": true}')


if __name__ == "__main__":
    unittest.main()
