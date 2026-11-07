"""Safe local webhook event processing implementation."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any, Dict


def execute_webhook(**kwargs: Any) -> Dict[str, Any]:
    """Validate and process a webhook payload locally.

    This implementation does not open a network listener and does not
    contact an external provider. It only validates an already-received
    webhook event and returns a structured local result.
    """

    payload = kwargs.get("payload")
    headers = kwargs.get("headers") or {}

    if not isinstance(payload, dict):
        return {
            "success": False,
            "status": "failed",
            "error": "Webhook payload must be a dictionary.",
        }

    if not isinstance(headers, dict):
        return {
            "success": False,
            "status": "failed",
            "error": "Webhook headers must be a dictionary.",
        }

    expected_token = kwargs.get("expected_token")
    provided_token = headers.get("X-Webhook-Token") or headers.get("x-webhook-token")

    if expected_token is not None:
        if not isinstance(expected_token, str) or not expected_token:
            return {
                "success": False,
                "status": "failed",
                "error": "Expected webhook token must be a non-empty string.",
            }

        if not isinstance(provided_token, str) or not hmac.compare_digest(
            provided_token,
            expected_token,
        ):
            return {
                "success": False,
                "status": "rejected",
                "error": "Webhook token validation failed.",
            }

    secret = kwargs.get("secret")
    signature = headers.get("X-Webhook-Signature") or headers.get(
        "x-webhook-signature"
    )

    if secret is not None:
        if not isinstance(secret, str) or not secret:
            return {
                "success": False,
                "status": "failed",
                "error": "Webhook secret must be a non-empty string.",
            }

        if not isinstance(signature, str) or not signature:
            return {
                "success": False,
                "status": "rejected",
                "error": "Webhook signature is missing.",
            }

        canonical_payload = kwargs.get("raw_body")

        if not isinstance(canonical_payload, (bytes, bytearray)):
            return {
                "success": False,
                "status": "failed",
                "error": "raw_body bytes are required for signature validation.",
            }

        expected_signature = hmac.new(
            secret.encode("utf-8"),
            bytes(canonical_payload),
            hashlib.sha256,
        ).hexdigest()

        supplied_signature = signature.removeprefix("sha256=")

        if not hmac.compare_digest(
            supplied_signature,
            expected_signature,
        ):
            return {
                "success": False,
                "status": "rejected",
                "error": "Webhook signature validation failed.",
            }

    return {
        "success": True,
        "status": "accepted",
        "execution_mode": "local_reference",
        "event_type": kwargs.get("event_type"),
        "payload": payload,
        "message": (
            "Webhook event validated and processed locally; "
            "no external provider was contacted."
        ),
    }


def register_webhook_implementation(executor: Any) -> None:
    """Register the webhook implementation with a ToolExecutor."""

    executor.register_implementation(
        "webhook",
        execute_webhook,
    )
