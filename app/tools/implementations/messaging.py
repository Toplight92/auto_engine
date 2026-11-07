"""Safe local messaging implementation for Auto Engine."""

from __future__ import annotations

from typing import Any, Dict


SUPPORTED_OPERATIONS = {"send", "receive", "prepare"}


def execute_messaging(**kwargs: Any) -> Dict[str, Any]:
    """Process a messaging operation through the local reference adapter.

    No external messaging provider is contacted by this implementation.
    Provider-specific adapters can replace it later.
    """

    operation = str(kwargs.get("operation", "prepare")).strip().lower()

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported messaging operation: {operation}")

    channel = kwargs.get("channel")
    recipient = kwargs.get("recipient")
    message = kwargs.get("message")

    if operation == "send" and not isinstance(recipient, str):
        return {
            "success": False,
            "status": "failed",
            "error": "A recipient is required for send operations.",
        }

    if operation in {"send", "prepare"} and not isinstance(message, str):
        return {
            "success": False,
            "status": "failed",
            "error": "A message string is required.",
        }

    return {
        "success": True,
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "operation": operation,
        "channel": channel,
        "recipient": recipient,
        "message": message,
        "provider_contacted": False,
        "note": (
            "Messaging operation simulated by the local reference "
            "implementation; no external messaging provider was contacted."
        ),
    }


def register_messaging_implementation(executor: Any) -> None:
    """Register the messaging implementation with a ToolExecutor."""

    executor.register_implementation(
        "messaging",
        execute_messaging,
    )
