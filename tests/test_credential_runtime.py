import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.credential_runtime import (
    create_provider_connection_registry,
    unlock_credential_vault,
)
from app.core.credential_vault import CredentialVault


class CredentialRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "vault" / "credentials.vault"
        self.passphrase = "runtime test passphrase"

    def test_unlock_uses_explicit_passphrase_and_custom_path(self):
        vault = unlock_credential_vault(path=self.path, passphrase=self.passphrase)
        self.assertIsInstance(vault, CredentialVault)
        self.assertTrue(self.path.exists())

    def test_unlock_prompts_when_passphrase_is_not_supplied(self):
        with patch(
            "app.core.credential_runtime.getpass.getpass",
            return_value=self.passphrase,
        ) as prompt:
            vault = unlock_credential_vault(path=self.path)
        prompt.assert_called_once()
        self.assertIsInstance(vault, CredentialVault)

    def test_unlock_rejects_short_passphrase_before_creating_vault(self):
        with self.assertRaisesRegex(ValueError, "at least 12 characters"):
            unlock_credential_vault(path=self.path, passphrase="too-short")
        self.assertFalse(self.path.exists())

    def test_registry_uses_unlocked_vault_resolver(self):
        vault = unlock_credential_vault(path=self.path, passphrase=self.passphrase)
        vault.set("provider/test", {"token": "runtime-secret"})
        registry = create_provider_connection_registry(vault)
        self.assertEqual(registry._credential_resolver("provider/test"), {
            "token": "runtime-secret"
        })

    def test_registry_factory_requires_unlocked_vault(self):
        with self.assertRaisesRegex(TypeError, "unlocked CredentialVault"):
            create_provider_connection_registry(object())


if __name__ == "__main__":
    unittest.main()
