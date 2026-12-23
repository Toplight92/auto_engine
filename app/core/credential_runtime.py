"""Explicit local unlock and provider-registry wiring for the Auto Engine host."""
from __future__ import annotations

import getpass
from pathlib import Path
from typing import Optional

from app.core.credential_vault import CredentialVault
from app.core.provider_connections import ProviderConnectionRegistry


DEFAULT_VAULT_PATH = Path.home() / ".auto_engine" / "credentials.vault"


def unlock_credential_vault(
    *,
    path: Optional[str | Path] = None,
    passphrase: Optional[str] = None,
) -> CredentialVault:
    """Unlock the local vault without persisting its passphrase.

    When no passphrase is supplied by the caller, prompt interactively. This
    function deliberately does not read passphrases from environment variables
    or dotenv files.
    """
    supplied_passphrase = passphrase
    if supplied_passphrase is None:
        supplied_passphrase = getpass.getpass("Auto Engine credential vault passphrase: ")
    if not isinstance(supplied_passphrase, str) or len(supplied_passphrase) < 12:
        raise ValueError("Vault passphrase must contain at least 12 characters.")
    return CredentialVault(path or DEFAULT_VAULT_PATH, supplied_passphrase)


def create_provider_connection_registry(
    vault: CredentialVault,
) -> ProviderConnectionRegistry:
    """Create the provider registry with the unlocked vault as its resolver."""
    if not isinstance(vault, CredentialVault):
        raise TypeError("An unlocked CredentialVault instance is required.")
    return ProviderConnectionRegistry(credential_resolver=vault.resolve)
