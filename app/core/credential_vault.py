"""Local encrypted credential storage for the Auto Engine host runtime.

The vault uses a passphrase-derived key and authenticated encryption. The key is
held only in process memory; the passphrase and plaintext credentials are never
written to disk by this module. Keep the vault file in a private local directory
and unlock it explicitly when starting the host runtime.
"""
from __future__ import annotations

import base64
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Mapping

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


_FORMAT_VERSION = 1
_SALT_BYTES = 16
_REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,299}$")


class CredentialVaultError(RuntimeError):
    """Base error for safe credential-vault failures."""


class CredentialVault:
    """Encrypted local secret store compatible with ProviderConnection.secret_ref.

    Passphrases should be obtained from an interactive prompt or an external
    secret-injection mechanism by the host application. Never hard-code them.
    """

    def __init__(self, path: str | Path, passphrase: str) -> None:
        if not isinstance(passphrase, str) or len(passphrase) < 12:
            raise ValueError("Vault passphrase must contain at least 12 characters.")
        self.path = Path(path).expanduser()
        self._fernet: Fernet
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        if self.path.is_symlink():
            raise CredentialVaultError("Credential vault path must not be a symbolic link.")

        if self.path.exists():
            envelope = self._read_envelope()
            salt = self._decode_field(envelope, "salt")
            if len(salt) != _SALT_BYTES:
                raise CredentialVaultError("Credential vault has an invalid salt.")
            self._fernet = self._derive_fernet(passphrase, salt)
            try:
                plaintext = self._fernet.decrypt(self._decode_field(envelope, "ciphertext"))
                payload = json.loads(plaintext.decode("utf-8"))
            except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                raise CredentialVaultError(
                    "Credential vault could not be unlocked; check the passphrase or vault integrity."
                ) from None
            if not isinstance(payload, dict) or payload.get("version") != _FORMAT_VERSION:
                raise CredentialVaultError("Credential vault payload version is unsupported.")
            secrets = payload.get("secrets")
            if not isinstance(secrets, dict):
                raise CredentialVaultError("Credential vault payload is malformed.")
            self._secrets = self._validate_secrets(secrets)
            self._salt = salt
            self._restrict_file_permissions()
        else:
            self._salt = os.urandom(_SALT_BYTES)
            self._fernet = self._derive_fernet(passphrase, self._salt)
            self._secrets: Dict[str, Dict[str, Any]] = {}
            self._write()

    @staticmethod
    def _derive_fernet(passphrase: str, salt: bytes) -> Fernet:
        kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
        key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
        return Fernet(key)

    @staticmethod
    def _validate_ref(secret_ref: str) -> str:
        if not isinstance(secret_ref, str) or not _REF_PATTERN.fullmatch(secret_ref):
            raise ValueError("secret_ref must be a non-empty safe reference of at most 300 characters.")
        return secret_ref

    @staticmethod
    def _validate_secret(value: Mapping[str, Any]) -> Dict[str, Any]:
        if not isinstance(value, Mapping) or not value:
            raise ValueError("Credentials must be a non-empty mapping.")
        if any(not isinstance(key, str) or not key.strip() for key in value):
            raise ValueError("Credential names must be non-empty strings.")
        try:
            encoded = json.dumps(dict(value), ensure_ascii=False, separators=(",", ":"))
            decoded = json.loads(encoded)
        except (TypeError, ValueError):
            raise ValueError("Credentials must contain JSON-serializable values.") from None
        if not isinstance(decoded, dict) or not decoded:
            raise ValueError("Credentials must be a non-empty mapping.")
        return decoded

    @classmethod
    def _validate_secrets(cls, secrets: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        validated: Dict[str, Dict[str, Any]] = {}
        for ref, credentials in secrets.items():
            validated[cls._validate_ref(ref)] = cls._validate_secret(credentials)
        return validated

    @staticmethod
    def _decode_field(envelope: Dict[str, Any], name: str) -> bytes:
        value = envelope.get(name)
        if not isinstance(value, str):
            raise CredentialVaultError("Credential vault envelope is malformed.")
        try:
            return base64.urlsafe_b64decode(value.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            raise CredentialVaultError("Credential vault envelope is malformed.") from None

    def _read_envelope(self) -> Dict[str, Any]:
        try:
            envelope = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            raise CredentialVaultError("Credential vault file cannot be read.") from None
        if not isinstance(envelope, dict) or envelope.get("version") != _FORMAT_VERSION:
            raise CredentialVaultError("Credential vault format is unsupported.")
        return envelope

    def _restrict_file_permissions(self) -> None:
        try:
            os.chmod(self.path, 0o600)
        except OSError as exc:
            raise CredentialVaultError("Credential vault file permissions could not be secured.") from exc

    def _write(self) -> None:
        payload = json.dumps(
            {"version": _FORMAT_VERSION, "secrets": self._secrets},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        envelope = json.dumps(
            {
                "version": _FORMAT_VERSION,
                "salt": base64.urlsafe_b64encode(self._salt).decode("ascii"),
                "ciphertext": base64.urlsafe_b64encode(self._fernet.encrypt(payload)).decode("ascii"),
            },
            separators=(",", ":"),
        )
        fd, temporary_name = tempfile.mkstemp(prefix=".credential-vault-", dir=str(self.path.parent))
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(envelope)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, self.path)
            self._restrict_file_permissions()
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

    def set(self, secret_ref: str, credentials: Mapping[str, Any]) -> None:
        """Add or replace credentials under a non-secret reference."""
        ref = self._validate_ref(secret_ref)
        self._secrets[ref] = self._validate_secret(credentials)
        self._write()

    def get(self, secret_ref: str) -> Dict[str, Any]:
        """Resolve credentials for a provider execution; returns a fresh copy."""
        ref = self._validate_ref(secret_ref)
        try:
            value = self._secrets[ref]
        except KeyError:
            raise CredentialVaultError("No credentials are stored for the requested reference.") from None
        return json.loads(json.dumps(value))

    def delete(self, secret_ref: str) -> bool:
        """Delete a credential reference. Returns False when it was not present."""
        ref = self._validate_ref(secret_ref)
        if ref not in self._secrets:
            return False
        del self._secrets[ref]
        self._write()
        return True

    def list_refs(self) -> list[str]:
        """List references only; never expose credential values."""
        return sorted(self._secrets)

    def resolve(self, secret_ref: str) -> Dict[str, Any]:
        """Drop-in credential resolver for ProviderConnectionRegistry."""
        return self.get(secret_ref)
