import json
import os
import tempfile
import unittest
from pathlib import Path

from app.core.credential_vault import CredentialVault, CredentialVaultError
from app.core.provider_connections import (
    ProviderAdapterProfile,
    ProviderConnection,
    ProviderConnectionRegistry,
)


class CredentialVaultTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "private" / "credentials.vault"
        self.passphrase = "correct horse battery staple"

    def test_round_trip_and_reference_only_listing(self):
        vault = CredentialVault(self.path, self.passphrase)
        vault.set("secret-manager://figma/team-token", {"access_token": "sensitive-value"})
        self.assertEqual(vault.get("secret-manager://figma/team-token"), {
            "access_token": "sensitive-value"
        })
        self.assertEqual(vault.list_refs(), ["secret-manager://figma/team-token"])
        self.assertNotIn("sensitive-value", self.path.read_text(encoding="utf-8"))

    def test_reopens_with_same_passphrase(self):
        vault = CredentialVault(self.path, self.passphrase)
        vault.set("provider/openai", {"api_key": "key-value"})
        reopened = CredentialVault(self.path, self.passphrase)
        self.assertEqual(reopened.get("provider/openai"), {"api_key": "key-value"})

    def test_wrong_passphrase_fails_closed(self):
        CredentialVault(self.path, self.passphrase).set("provider/openai", {"api_key": "secret"})
        with self.assertRaisesRegex(CredentialVaultError, "could not be unlocked"):
            CredentialVault(self.path, "a different and incorrect passphrase")

    def test_tampered_ciphertext_fails_closed(self):
        CredentialVault(self.path, self.passphrase).set("provider/openai", {"api_key": "secret"})
        envelope = json.loads(self.path.read_text(encoding="utf-8"))
        envelope["ciphertext"] = "AAAA"
        self.path.write_text(json.dumps(envelope), encoding="utf-8")
        with self.assertRaises(CredentialVaultError):
            CredentialVault(self.path, self.passphrase)

    def test_missing_reference_does_not_return_empty_credentials(self):
        vault = CredentialVault(self.path, self.passphrase)
        with self.assertRaisesRegex(CredentialVaultError, "No credentials are stored"):
            vault.resolve("provider/missing")

    def test_delete_removes_reference(self):
        vault = CredentialVault(self.path, self.passphrase)
        vault.set("provider/openai", {"api_key": "secret"})
        self.assertTrue(vault.delete("provider/openai"))
        self.assertFalse(vault.delete("provider/openai"))
        self.assertEqual(vault.list_refs(), [])

    def test_rejects_weak_passphrase_and_invalid_credentials(self):
        with self.assertRaises(ValueError):
            CredentialVault(self.path, "short")
        vault = CredentialVault(self.path, self.passphrase)
        with self.assertRaises(ValueError):
            vault.set("provider/empty", {})
        with self.assertRaises(ValueError):
            vault.set("provider/not-json", {"token": object()})

    def test_restricts_file_permissions_on_posix(self):
        vault = CredentialVault(self.path, self.passphrase)
        vault.set("provider/openai", {"api_key": "secret"})
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)

    def test_registry_can_use_vault_as_credential_resolver(self):
        vault = CredentialVault(self.path, self.passphrase)
        vault.set("secret-manager://figma/token", {"token": "transient-token"})
        registry = ProviderConnectionRegistry(credential_resolver=vault.resolve)
        registry.register_adapter(
            ProviderAdapterProfile(
                provider="figma",
                adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"],
                operations=["create_design"],
                execution_methods=["api"],
                production_ready=True,
            ),
            executor=lambda connection, credentials, operation, arguments: {
                "success": True,
                "provider": connection.provider,
                "operation": operation,
                "execution_reference": "figma-job-1",
                "observed_token": credentials["token"],
            },
        )
        registry.register_connection(
            ProviderConnection(
                connection_id="figma-owner",
                provider="figma",
                owner="engine_owner",
                account_ref="figma-account",
                auth_method="oauth2",
                execution_method="api",
                granted_scopes=[],
                secret_ref="secret-manager://figma/token",
            )
        )
        resolution = registry.resolve(
            provider="figma",
            capability="ui_ux_design",
            operation="create_design",
            account_owner="engine_owner",
            purpose="Create approved design",
        )
        evidence = registry.execute(resolution)
        self.assertEqual(evidence["status"], "executed")
        self.assertNotIn("transient-token", str(evidence))
        self.assertNotIn("secret_ref", evidence)


if __name__ == "__main__":
    unittest.main()
