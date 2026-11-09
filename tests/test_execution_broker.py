"""Tests for the host-mediated external execution broker."""

import json
import unittest
from unittest.mock import patch

from app.upgrade.execution_broker import CapabilityExecutionBroker


class FakeResponse:
    status = 200

    def read(self, limit):
        return b'{"ok":true}'

    def getheaders(self):
        return [
            ("Content-Type", "application/json"),
            ("Set-Cookie", "secret=not-returned"),
        ]


class FakeConnection:
    calls = []
    requests = []

    def __init__(self, host, *, port, pinned_ip, timeout, context):
        self.calls.append({
            "host": host,
            "port": port,
            "pinned_ip": pinned_ip,
        })
        self.request_data = None

    def request(self, method, path, *, body=None, headers=None):
        self.request_data = (method, path, body, headers)
        self.requests.append(self.request_data)

    def getresponse(self):
        return FakeResponse()

    def close(self):
        pass


class CapabilityExecutionBrokerTests(unittest.TestCase):
    def setUp(self):
        FakeConnection.calls = []
        FakeConnection.requests = []
        self.broker = CapabilityExecutionBroker(
            allowed_domains=["api.example.com"],
            allowed_endpoints=["https://api.example.com/v1/items/{item_id}"],
            permissions=["external_read"],
            credential_refs=["example_token"],
            credential_provider=lambda alias: "host-secret-token",
            connection_factory=FakeConnection,
        )
        self.public_dns = patch(
            "app.upgrade.research_provider.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("93.184.216.34", 443))],
        )
        self.public_dns.start()
        self.addCleanup(self.public_dns.stop)

    def test_read_request_uses_pinned_domain_and_filters_response_headers(self):
        result = self.broker.handle(
            "http_request",
            method="GET",
            url="https://api.example.com/v1/items/42?limit=2",
        )

        self.assertEqual(result["status_code"], 200)
        self.assertEqual(result["body"], '{"ok":true}')
        self.assertEqual(result["headers"], {"content-type": "application/json"})
        self.assertEqual(FakeConnection.calls[0]["pinned_ip"], "93.184.216.34")

    def test_unlisted_domain_is_rejected_before_connection(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://attacker.example/v1/items",
            )
        self.assertEqual(FakeConnection.calls, [])

    def test_route_template_does_not_authorize_nested_child_routes(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://api.example.com/v1/items/42/admin",
            )
        self.assertEqual(FakeConnection.calls, [])

    def test_broad_trailing_slash_prefix_is_not_a_valid_endpoint_contract(self):
        with self.assertRaisesRegex(ValueError, "route templates"):
            CapabilityExecutionBroker(
                allowed_domains=["api.example.com"],
                allowed_endpoints=["https://api.example.com/v1/items/"],
                permissions=["external_read"],
            )

    def test_unlisted_api_path_is_rejected_before_connection(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://api.example.com/v1/users",
            )
        self.assertEqual(FakeConnection.calls, [])

    def test_encoded_path_traversal_is_rejected(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://api.example.com/v1/items/%2e%2e/users",
            )
        self.assertEqual(FakeConnection.calls, [])

    def test_private_dns_answer_is_rejected_before_connection(self):
        with patch(
            "app.upgrade.research_provider.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
        ):
            with self.assertRaises(ValueError):
                self.broker.handle(
                    "http_request",
                    method="GET",
                    url="https://api.example.com/v1/items/42",
                )
        self.assertEqual(FakeConnection.calls, [])

    def test_write_requires_contract_permission_and_execution_approval(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="POST",
                url="https://api.example.com/v1/items/42",
                body="{}",
            )
        write_broker = CapabilityExecutionBroker(
            allowed_domains=["api.example.com"],
            allowed_endpoints=["https://api.example.com/v1/items/{item_id}"],
            permissions=["external_write"],
            connection_factory=FakeConnection,
        )
        with self.assertRaises(PermissionError):
            write_broker.handle(
                "http_request",
                method="POST",
                url="https://api.example.com/v1/items/42",
                body="{}",
            )
        result = write_broker.handle(
            "http_request",
            method="POST",
            url="https://api.example.com/v1/items/42",
            body="{}",
            write_authorized=True,
        )
        self.assertEqual(result["status_code"], 200)

    def test_credential_is_injected_on_host_and_never_returned(self):
        result = self.broker.handle(
            "http_request",
            method="GET",
            url="https://api.example.com/v1/items/42",
            credential_ref="example_token",
        )
        request_headers = FakeConnection.requests[-1][3]
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(
            request_headers["Authorization"],
            "Bearer host-secret-token",
        )
        self.assertNotIn("host-secret-token", json.dumps(result))

    def test_generated_code_cannot_supply_its_own_authorization_header(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://api.example.com/v1/items/42",
                headers={"Authorization": "Bearer attacker-token"},
            )

    def test_unapproved_credential_alias_is_rejected(self):
        with self.assertRaises(PermissionError):
            self.broker.handle(
                "http_request",
                method="GET",
                url="https://api.example.com/v1/items/42",
                credential_ref="admin_token",
            )

    def test_request_body_is_bounded(self):
        with self.assertRaises(ValueError):
            write_broker = CapabilityExecutionBroker(
                allowed_domains=["api.example.com"],
                allowed_endpoints=["https://api.example.com/v1/items/{item_id}"],
                permissions=["external_write"],
                connection_factory=FakeConnection,
            )
            write_broker.handle(
                "http_request",
                method="POST",
                url="https://api.example.com/v1/items/42",
                body="x" * (CapabilityExecutionBroker.MAX_BODY_BYTES + 1),
                write_authorized=True,
            )


if __name__ == "__main__":
    unittest.main()
