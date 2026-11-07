"""Safe local email implementation for Auto Engine."""

from __future__ import annotations

from typing import Any, Dict

SUPPORTED_OPERATIONS = {"send", "receive", "prepare"}


def execute_email(**kwargs: Any) -> Dict[str, Any]:
    """Process an email operation through the local reference adapter.

    No external mail provider or SMTP server is contacted.
    """

    operation = str(kwargs.get("operation", "prepare")).strip().lower()

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported email operation: {operation}")

    recipient = kwargs.get("recipient")
    subject = kwargs.get("subject")
    body = kwargs.get("body")

    if operation == "send" and not isinstance(recipient, str):
        return {
            "success": False,
            "status": "failed",
            "error": "A recipient is required for send operations.",
        }

    if operation in {"send", "prepare"}:
        if not isinstance(subject, str):
            return {
                "success": False,
                "status": "failed",
                "error": "A subject string is required.",
            }

        if not isinstance(body, str):
            return {
                "success": False,
                "status": "failed",
                "error": "An email body string is required.",
            }

    return {
        "success": True,
        "status": "simulated",
        "execution_mode": "reference",
        "backend": "local_reference",
        "operation": operation,
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "provider_contacted": False,
        "note": (
            "Email operation simulated by the local reference implementation; "
            "no external email provider or SMTP server was contacted."
        ),
    }


def register_email_implementation(executor: Any) -> None:
    """Register the email implementation."""

    executor.register_implementation(
        "email",
        execute_email,
    )
