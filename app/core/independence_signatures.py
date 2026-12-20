"""Ed25519 signing and verification for external independence attestations."""
from __future__ import annotations

import base64
import json
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class AttestationSignatureError(ValueError):
    """Raised when an attestation key or signature is invalid."""


def canonical_report_bytes(report: dict[str, Any]) -> bytes:
    """Serialize every report field except signature deterministically."""
    if not isinstance(report, dict):
        raise AttestationSignatureError("Report must be an object.")
    payload = {key: value for key, value in report.items() if key != "signature"}
    try:
        return json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise AttestationSignatureError("Report contains unsupported values.") from None


def sign_report(report: dict[str, Any], private_key_pem: bytes) -> dict[str, Any]:
    """Return a copy of report signed with an Ed25519 private PEM key."""
    try:
        key = serialization.load_pem_private_key(private_key_pem, password=None)
    except (TypeError, ValueError):
        raise AttestationSignatureError("Unable to load Ed25519 private key.") from None
    if not isinstance(key, Ed25519PrivateKey):
        raise AttestationSignatureError("Signing key must be Ed25519.")
    signed = dict(report)
    signed.pop("signature", None)
    signature = key.sign(canonical_report_bytes(signed))
    signed["signature"] = base64.b64encode(signature).decode("ascii")
    return signed


def verify_report_signature(report: dict[str, Any], public_key_pem: bytes) -> bool:
    """Verify an Ed25519 signature using a public key only."""
    try:
        key = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(key, Ed25519PublicKey):
            return False
        signature_text = report.get("signature")
        if not isinstance(signature_text, str):
            return False
        signature = base64.b64decode(signature_text, validate=True)
        key.verify(signature, canonical_report_bytes(report))
        return True
    except Exception:
        return False
