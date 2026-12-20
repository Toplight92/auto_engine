"""Tests for Ed25519 external independence attestations and runner orchestration."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.independence_signatures import sign_report, verify_report_signature
from app.core.client_independence_runner import run_independence_verification


class IndependenceSignatureTests(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.private_pem = self.private.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        self.public_pem = self.private.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def test_ed25519_signature_verifies_and_tampering_fails(self):
        report = {"project_id": "P-1", "nonce": "long-unique-nonce-12345"}
        signed = sign_report(report, self.private_pem)
        self.assertTrue(verify_report_signature(signed, self.public_pem))
        signed["project_id"] = "P-2"
        self.assertFalse(verify_report_signature(signed, self.public_pem))


    def test_runner_aborts_without_probing_when_engine_stop_cannot_be_confirmed(self):
        with tempfile.TemporaryDirectory() as directory:
            key_path = Path(directory) / "signing.pem"
            key_path.write_bytes(self.private_pem)
            key_path.chmod(0o600)
            config = {
                "project_id": "P-1",
                "project_code": "AE-2026-000001",
                "handover_reference": "handover-1",
                "runtime_id": "runtime-1",
                "delivery_mode": "hosted_application",
                "signing_private_key_file": str(key_path),
                "ssh": {
                    "auto_engine": {
                        "host": "engine-host", "identity_file": "/id",
                        "known_hosts_file": "/known", "service": "auto-engine.service",
                    },
                    "client_runtime": {
                        "host": "client-host", "identity_file": "/client-id",
                        "known_hosts_file": "/known", "compose_file": "/srv/compose.yml",
                        "service": "api",
                    },
                },
                "runtime": {
                    "health_url": "https://client.example/health",
                    "operation": {"url": "https://client.example/canary"},
                    "persistence": {
                        "write_url": "https://client.example/records",
                        "read_url_template": "https://client.example/records/{record_id}",
                    },
                },
            }
            with patch("app.core.client_independence_runner._ssh", side_effect=[None, RuntimeError("not stopped")]):
                with patch("app.core.client_independence_runner._http") as http:
                    with self.assertRaises(RuntimeError):
                        run_independence_verification(config)
                    http.assert_not_called()

    def test_runner_stops_engine_before_probes_and_signs_report(self):
        with tempfile.TemporaryDirectory() as directory:
            key_path = Path(directory) / "signing.pem"
            key_path.write_bytes(self.private_pem)
            key_path.chmod(0o600)
            config = {
                "project_id": "P-1",
                "project_code": "AE-2026-000001",
                "handover_reference": "ownership-ref",
                "runtime_id": "runtime-1",
                "delivery_mode": "hosted_application",
                "signing_private_key_file": str(key_path),
                "ssh": {
                    "auto_engine": {
                        "host": "auto-engine-host",
                        "identity_file": "/secure/ssh/engine-id",
                        "known_hosts_file": "/secure/ssh/known_hosts",
                        "service": "auto-engine.service",
                    },
                    "client_runtime": {
                        "host": "client-runtime-host",
                        "identity_file": "/secure/ssh/client-id",
                        "known_hosts_file": "/secure/ssh/known_hosts",
                        "compose_file": "/srv/client/docker-compose.yml",
                        "service": "api",
                    },
                },
                "runtime": {
                    "health_url": "https://client.example/health",
                    "operation": {"url": "https://client.example/canary", "method": "POST",
                                  "json_body": {"action": "canary"}, "expected_status": 200},
                    "persistence": {
                        "write_url": "https://client.example/test-records",
                        "write_json_body": {"value": "test"},
                        "write_expected_status": 201,
                        "read_url_template": "https://client.example/test-records/{record_id}",
                    },
                    "scheduled_work": {"url": "https://client.example/scheduler/last-run"},
                    "essential_integrations": [{"url": "https://client.example/integrations/health"}],
                },
            }
            ssh_calls = []
            def fake_ssh(_config, command):
                ssh_calls.append((_config, command))
                return None
            http_calls = []
            def fake_http(method, url, body=None, token=None, timeout=20):
                http_calls.append((method, url, body))
                if url.endswith("/health"):
                    return 200, {"status": "healthy"}
                if url.endswith("/canary"):
                    return 200, {"ok": True}
                if url.endswith("/test-records"):
                    return 201, {"id": "record-9"}
                if url.endswith("/test-records/record-9"):
                    return 200, {"verification_nonce": body_nonce[0]}
                return 200, {"ok": True}
            body_nonce = [None]
            def capture_http(method, url, body=None, token=None, timeout=20):
                if url.endswith("/test-records") and body:
                    body_nonce[0] = body["verification_nonce"]
                return fake_http(method, url, body, token, timeout)

            with patch("app.core.client_independence_runner._ssh", side_effect=fake_ssh), \
                 patch("app.core.client_independence_runner._http", side_effect=capture_http):
                report = run_independence_verification(config)

            self.assertEqual(len(ssh_calls), 3)
            self.assertIn("systemctl stop", ssh_calls[0][1])
            self.assertIn("systemctl is-active", ssh_calls[1][1])
            self.assertIn("docker compose", ssh_calls[2][1])
            self.assertEqual(ssh_calls[0][0]["host"], "auto-engine-host")
            self.assertEqual(ssh_calls[2][0]["host"], "client-runtime-host")
            self.assertEqual(report["auto_engine_state"], "stopped")
            self.assertTrue(verify_report_signature(report, self.public_pem))
            self.assertEqual(
                {item["name"] for item in report["checks"]},
                {"runtime_health", "client_operation", "persistence_after_restart",
                 "scheduled_work", "essential_integrations"},
            )
            self.assertTrue(all(item["passed"] for item in report["checks"]))


if __name__ == "__main__":
    unittest.main()
