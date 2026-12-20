"""Generate a secure client-owned SMTP email adapter."""

from __future__ import annotations


def apply_client_runtime_email(
    files: dict[str, str], integration_names: list[str]
) -> None:
    """Include SMTP email only when the project explicitly requests email."""
    normalized = {
        item.strip().casefold()
        for item in integration_names
        if isinstance(item, str) and item.strip()
    }
    if "email" not in normalized:
        return

    files["email_adapter.py"] = r'''"""Client-owned SMTP email adapter; receiving is intentionally separate."""
import os
import smtplib
import ssl
from email.message import EmailMessage


def _enabled(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _valid_email(value):
    if not isinstance(value, str):
        return False
    value = value.strip()
    if not value or len(value) > 254 or any(char in value for char in "\r\n\t "):
        return False
    if value.count("@") != 1:
        return False
    local, domain = value.rsplit("@", 1)
    return bool(local and domain and "." in domain and not domain.startswith(".") and not domain.endswith("."))


def _settings():
    host = os.environ.get("CLIENT_SMTP_HOST", "").strip()
    sender = os.environ.get("CLIENT_SMTP_FROM", "").strip()
    if not host or any(char in host for char in "\r\n\t /"):
        return None
    if not _valid_email(sender):
        return None
    try:
        port = int(os.environ.get("CLIENT_SMTP_PORT", "587"))
        timeout = int(os.environ.get("CLIENT_SMTP_TIMEOUT", "15"))
    except (TypeError, ValueError):
        return None
    if not 1 <= port <= 65535 or not 1 <= timeout <= 60:
        return None
    username = os.environ.get("CLIENT_SMTP_USERNAME", "")
    password = os.environ.get("CLIENT_SMTP_PASSWORD", "")
    if bool(username) != bool(password):
        return None
    use_ssl = _enabled("CLIENT_SMTP_USE_SSL", False)
    starttls = _enabled("CLIENT_SMTP_STARTTLS", not use_ssl)
    if use_ssl == starttls:
        return None
    return {
        "host": host, "port": port, "timeout": timeout,
        "username": username, "password": password, "sender": sender,
        "use_ssl": use_ssl, "starttls": starttls,
    }


def _connect(settings):
    context = ssl.create_default_context()
    connection = None
    try:
        if settings["use_ssl"]:
            connection = smtplib.SMTP_SSL(
                settings["host"], settings["port"],
                timeout=settings["timeout"], context=context,
            )
        else:
            connection = smtplib.SMTP(
                settings["host"], settings["port"], timeout=settings["timeout"],
            )
            connection.ehlo()
            connection.starttls(context=context)
            connection.ehlo()
        if settings["username"]:
            connection.login(settings["username"], settings["password"])
        return connection
    except Exception:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
        raise


def _close(connection):
    if connection is None:
        return
    try:
        connection.quit()
    except Exception:
        try:
            connection.close()
        except Exception:
            pass


def execute_client_email(**kwargs):
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in {"prepare", "test_connection", "send", "receive"}:
        return {
            "success": False, "status": "unsupported",
            "provider": "smtp", "provider_contacted": False,
            "error": "Unsupported email operation.",
        }
    if operation == "receive":
        return {
            "success": False, "status": "unsupported",
            "provider": "smtp", "provider_contacted": False,
            "error": "Receiving email requires a separately configured IMAP adapter.",
        }
    if operation == "test_connection":
        settings = _settings()
        if settings is None:
            return {
                "success": False, "status": "provider_unconfigured",
                "provider": "smtp", "provider_contacted": False,
                "error": "SMTP host, sender, credentials and secure transport settings are incomplete.",
            }
        connection = None
        try:
            connection = _connect(settings)
            return {
                "success": True, "status": "verified",
                "operation": operation, "provider": "smtp",
                "provider_contacted": True,
            }
        except Exception as exc:
            return {
                "success": False, "status": "connection_failed",
                "operation": operation, "provider": "smtp",
                "provider_contacted": True,
                "error": "SMTP verification failed (" + type(exc).__name__ + ").",
            }
        finally:
            _close(connection)

    recipient = kwargs.get("recipient")
    subject = kwargs.get("subject")
    body = kwargs.get("body")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255 or any(char in subject for char in "\r\n"):
        return {
            "success": False, "status": "invalid_input",
            "provider": "smtp", "provider_contacted": False,
            "error": "A subject of 1 to 255 characters without line breaks is required.",
        }
    if not isinstance(body, str) or len(body) > 100_000:
        return {
            "success": False, "status": "invalid_input",
            "provider": "smtp", "provider_contacted": False,
            "error": "An email body of at most 100000 characters is required.",
        }
    if operation == "prepare":
        if recipient is not None and not _valid_email(recipient):
            return {
                "success": False, "status": "invalid_input",
                "provider": "smtp", "provider_contacted": False,
                "error": "recipient must be a valid email address.",
            }
        return {
            "success": True, "status": "prepared",
            "operation": operation, "provider": "smtp",
            "provider_contacted": False,
            "recipient": recipient, "subject": subject,
        }
    if not _valid_email(recipient):
        return {
            "success": False, "status": "invalid_input",
            "provider": "smtp", "provider_contacted": False,
            "error": "recipient must be a valid email address.",
        }
    settings = _settings()
    if settings is None:
        return {
            "success": False, "status": "provider_unconfigured",
            "operation": operation, "provider": "smtp",
            "provider_contacted": False,
            "error": "SMTP host, sender, credentials and secure transport settings are incomplete.",
        }
    message = EmailMessage()
    message["From"] = settings["sender"]
    message["To"] = recipient.strip()
    message["Subject"] = subject
    message.set_content(body)
    connection = None
    try:
        connection = _connect(settings)
        refused = connection.send_message(message)
        if refused:
            return {
                "success": False, "status": "recipient_refused",
                "operation": operation, "provider": "smtp",
                "provider_contacted": True,
                "error": "The SMTP relay refused the recipient.",
            }
        return {
            "success": True, "status": "accepted_by_relay",
            "operation": operation, "provider": "smtp",
            "provider_contacted": True,
            "message_id": message.get("Message-ID"),
            "delivery_note": "SMTP relay acceptance is not proof of final delivery.",
        }
    except Exception as exc:
        return {
            "success": False, "status": "send_failed",
            "operation": operation, "provider": "smtp",
            "provider_contacted": True,
            "error": "SMTP send failed (" + type(exc).__name__ + ").",
        }
    finally:
        _close(connection)
'''

    env = files[".env.example"]
    additions = (
        "CLIENT_SMTP_HOST=smtp.example.com\n"
        "CLIENT_SMTP_PORT=587\n"
        "CLIENT_SMTP_TIMEOUT=15\n"
        "CLIENT_SMTP_USERNAME=replace-with-client-smtp-username\n"
        "CLIENT_SMTP_PASSWORD=replace-with-client-smtp-password\n"
        "CLIENT_SMTP_FROM=notifications@example.com\n"
        "CLIENT_SMTP_USE_SSL=false\n"
        "CLIENT_SMTP_STARTTLS=true\n"
    )
    if "CLIENT_SMTP_HOST=" not in env:
        files[".env.example"] = env + additions

    readme = files["README.md"]
    section = """

## Client-owned SMTP email integration

This adapter is included only when email is explicitly listed in the project
integrations. Configure the client's own SMTP host, port, sender and credentials
in the client runtime .env. Transport must use implicit TLS or STARTTLS with
certificate verification; insecure plaintext SMTP is not supported. Do not put
SMTP credentials in workflow payloads, source files or task results.

The allowlisted email_message workflow task supports local prepare,
read-only test_connection and one-recipient outbound send. Every email task
requires an explicit human-approval record in the workflow contract. Receiving
mail is unsupported until a separately configured IMAP adapter is added.
The adapter validates recipient and subject headers, bounds message size,
sanitizes SMTP errors and never returns credentials. SMTP relay acceptance is
not proof of final delivery; bounce processing and delivery tracking are not
included.
"""
    if "## Client-owned SMTP email integration" not in readme:
        files["README.md"] = readme + section
