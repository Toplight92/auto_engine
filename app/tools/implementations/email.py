"""Email preparation and optional SMTP delivery for Auto Engine."""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any, Dict, Optional

SUPPORTED_OPERATIONS = {"send", "receive", "prepare"}


def _enabled(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _smtp_settings() -> Optional[Dict[str, Any]]:
    """Load SMTP settings from the runtime environment, never from project input."""

    host = os.getenv("AUTO_ENGINE_SMTP_HOST", "").strip()
    sender = os.getenv("AUTO_ENGINE_SMTP_FROM", "").strip()
    if not host or not sender:
        return None

    try:
        port = int(os.getenv("AUTO_ENGINE_SMTP_PORT", "587"))
        timeout = int(os.getenv("AUTO_ENGINE_SMTP_TIMEOUT", "15"))
    except ValueError:
        return None

    if not 1 <= port <= 65535 or timeout <= 0:
        return None

    username = os.getenv("AUTO_ENGINE_SMTP_USERNAME", "")
    password = os.getenv("AUTO_ENGINE_SMTP_PASSWORD", "")
    if bool(username) != bool(password):
        return None

    use_ssl = _enabled("AUTO_ENGINE_SMTP_USE_SSL")
    starttls = _enabled("AUTO_ENGINE_SMTP_STARTTLS", default=not use_ssl)
    allow_insecure = _enabled("AUTO_ENGINE_SMTP_ALLOW_INSECURE")

    if use_ssl and starttls:
        return None
    if not use_ssl and not starttls and not allow_insecure:
        return None

    return {
        "host": host,
        "port": port,
        "timeout": timeout,
        "username": username,
        "password": password,
        "sender": sender,
        "use_ssl": use_ssl,
        "starttls": starttls,
    }


def _send_smtp(
    recipient: str,
    subject: str,
    body: str,
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    """Send one email through the configured SMTP relay."""

    message = EmailMessage()
    message["From"] = settings["sender"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    connection = None
    provider_contacted = False
    try:
        if settings["use_ssl"]:
            connection = smtplib.SMTP_SSL(
                settings["host"],
                settings["port"],
                timeout=settings["timeout"],
                context=ssl.create_default_context(),
            )
        else:
            connection = smtplib.SMTP(
                settings["host"],
                settings["port"],
                timeout=settings["timeout"],
            )

        provider_contacted = True
        if settings["starttls"]:
            connection.ehlo()
            connection.starttls(context=ssl.create_default_context())
            connection.ehlo()

        if settings["username"]:
            connection.login(settings["username"], settings["password"])

        refused = connection.send_message(message)
        if refused:
            return {
                "success": False,
                "status": "failed",
                "operation": "send",
                "provider_contacted": True,
                "error": "The SMTP server refused one or more recipients.",
            }

        return {
            "success": True,
            "status": "sent",
            "operation": "send",
            "recipient": recipient,
            "subject": subject,
            "provider_contacted": True,
            "backend": "smtp",
        }
    except Exception as exc:
        return {
            "success": False,
            "status": "failed",
            "operation": "send",
            "provider_contacted": provider_contacted,
            "error": f"SMTP delivery failed ({type(exc).__name__}).",
        }
    finally:
        if connection is not None:
            try:
                connection.quit()
            except Exception:
                try:
                    connection.close()
                except Exception:
                    pass


def execute_email(**kwargs: Any) -> Dict[str, Any]:
    """Prepare email locally or send it through explicitly configured SMTP.

    The send operation never reports success unless the SMTP relay accepts
    the message. Receiving email is not implemented by this adapter.
    """

    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported email operation: {operation}")

    recipient = kwargs.get("recipient")
    subject = kwargs.get("subject")
    body = kwargs.get("body")

    if operation == "send":
        if not isinstance(recipient, str) or not recipient.strip():
            return {
                "success": False,
                "status": "failed",
                "error": "A recipient is required for send operations.",
            }
        if not isinstance(subject, str) or not subject.strip():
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

        settings = _smtp_settings()
        if settings is None:
            return {
                "success": False,
                "status": "provider_unconfigured",
                "operation": "send",
                "provider_contacted": False,
                "error": (
                    "SMTP is not configured with a valid host, sender, "
                    "and secure transport settings; no email was sent."
                ),
            }
        return _send_smtp(recipient, subject, body, settings)

    if operation == "receive":
        return {
            "success": False,
            "status": "unsupported",
            "operation": "receive",
            "provider_contacted": False,
            "error": "Email receiving requires a separately configured IMAP adapter.",
        }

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
        "status": "prepared",
        "execution_mode": "local_native",
        "backend": "local",
        "operation": "prepare",
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "provider_contacted": False,
    }


def register_email_implementation(executor: Any) -> None:
    """Register the email implementation."""

    executor.register_implementation("email", execute_email)
