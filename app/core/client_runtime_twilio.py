"""Generate a client-owned Twilio messaging adapter for independent runtimes."""

from __future__ import annotations


def apply_client_runtime_twilio(
    files: dict[str, str], integration_names: list[str]
) -> None:
    """Include Twilio only when it is explicitly named by the client project."""
    normalized = {
        item.strip().casefold()
        for item in integration_names
        if isinstance(item, str) and item.strip()
    }
    if "twilio" not in normalized:
        return

    files["twilio_adapter.py"] = r'''"""Client-owned Twilio SMS and WhatsApp adapter."""
import base64
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_ROOT = "https://api.twilio.com/2010-04-01"
SID_ENV = "CLIENT_TWILIO_ACCOUNT_SID"
TOKEN_ENV = "CLIENT_TWILIO_AUTH_TOKEN"
SMS_FROM_ENV = "CLIENT_TWILIO_FROM"
WHATSAPP_FROM_ENV = "CLIENT_TWILIO_WHATSAPP_FROM"
SID_PATTERN = re.compile(r"AC[0-9a-fA-F]{32}")
PHONE_PATTERN = re.compile(r"\+[1-9][0-9]{7,14}")
MAX_MESSAGE_LENGTH = 1600
MAX_RESPONSE_BYTES = 1_000_000


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirectHandler)


def _credentials():
    sid = os.environ.get(SID_ENV, "").strip()
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not SID_PATTERN.fullmatch(sid) or not token:
        return None
    return sid, token


def _auth_header(sid, token):
    raw = (sid + ":" + token).encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _request(method, path, fields=None):
    credentials = _credentials()
    if credentials is None:
        return {
            "success": False, "status": "provider_unconfigured",
            "provider": "twilio", "provider_contacted": False,
            "error": SID_ENV + " and " + TOKEN_ENV + " must be configured.",
        }
    sid, token = credentials
    expected_account_path = "/Accounts/" + sid + ".json"
    expected_messages_path = "/Accounts/" + sid + "/Messages.json"
    if path not in {expected_account_path, expected_messages_path}:
        raise ValueError("Twilio path is outside the configured account allowlist.")
    if method not in {"GET", "POST"}:
        raise ValueError("Twilio method is not allowed.")
    body = None if fields is None else urlencode(fields).encode("utf-8")
    headers = {
        "Authorization": _auth_header(sid, token),
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = Request(API_ROOT + path, data=body, method=method, headers=headers)
    try:
        with _OPENER.open(request, timeout=15) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return {
            "success": False, "status": "provider_rejected",
            "provider": "twilio", "provider_contacted": True,
            "status_code": exc.code,
            "error": "Twilio rejected the request; check account permissions and message configuration.",
        }
    except (URLError, TimeoutError, OSError):
        return {
            "success": False, "status": "connection_failed",
            "provider": "twilio", "provider_contacted": False,
            "error": "Twilio could not be reached.",
        }
    if len(raw) > MAX_RESPONSE_BYTES:
        return {
            "success": False, "status": "response_too_large",
            "provider": "twilio", "provider_contacted": True,
            "status_code": status_code,
            "error": "Twilio response exceeded the configured size limit.",
        }
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeError, json.JSONDecodeError):
        return {
            "success": False, "status": "invalid_provider_response",
            "provider": "twilio", "provider_contacted": True,
            "status_code": status_code, "error": "Twilio returned invalid JSON.",
        }
    return {
        "success": True, "status": "connected", "provider": "twilio",
        "provider_contacted": True, "status_code": status_code, "data": data,
    }


def _phone(value):
    return isinstance(value, str) and bool(PHONE_PATTERN.fullmatch(value.strip()))


def execute_twilio_messaging(**kwargs):
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in {"prepare", "test_connection", "send", "receive"}:
        return {
            "success": False, "status": "unsupported",
            "provider": "twilio", "provider_contacted": False,
            "error": "Unsupported Twilio messaging operation.",
        }
    if operation == "receive":
        return {
            "success": False, "status": "unsupported",
            "provider": "twilio", "provider_contacted": False,
            "error": "Inbound messaging requires a separately deployed and signature-verified webhook.",
        }
    if operation == "prepare":
        channel = str(kwargs.get("channel", "sms")).strip().lower()
        if channel not in {"sms", "whatsapp"}:
            return {
                "success": False, "status": "invalid_input",
                "provider": "twilio", "provider_contacted": False,
                "error": "channel must be sms or whatsapp.",
            }
        message = kwargs.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_LENGTH:
            return {
                "success": False, "status": "invalid_input",
                "provider": "twilio", "provider_contacted": False,
                "error": "A non-empty message of at most 1600 characters is required.",
            }
        return {
            "success": True, "status": "prepared", "operation": operation,
            "provider": "twilio", "provider_contacted": False,
            "channel": channel,
        }
    if operation == "test_connection":
        credentials = _credentials()
        if credentials is None:
            return _request("GET", "/Accounts/invalid.json")
        result = _request("GET", "/Accounts/" + credentials[0] + ".json")
        result["operation"] = operation
        if result.get("success"):
            account = result.get("data", {})
            result["status"] = "verified"
            result["account_status"] = account.get("status")
            result["account_sid"] = account.get("sid")
            result.pop("data", None)
        return result

    channel = str(kwargs.get("channel", "sms")).strip().lower()
    if channel not in {"sms", "whatsapp"}:
        return {
            "success": False, "status": "invalid_input",
            "provider": "twilio", "provider_contacted": False,
            "error": "channel must be sms or whatsapp.",
        }
    message = kwargs.get("message")
    recipient = kwargs.get("recipient")
    if not isinstance(message, str) or not message.strip() or len(message) > MAX_MESSAGE_LENGTH:
        return {
            "success": False, "status": "invalid_input",
            "provider": "twilio", "provider_contacted": False,
            "error": "A non-empty message of at most 1600 characters is required.",
        }
    if not _phone(recipient):
        return {
            "success": False, "status": "invalid_input",
            "provider": "twilio", "provider_contacted": False,
            "error": "recipient must be a valid E.164 international phone number.",
        }
    sender_env = WHATSAPP_FROM_ENV if channel == "whatsapp" else SMS_FROM_ENV
    sender = os.environ.get(sender_env, "").strip()
    if channel == "whatsapp":
        if sender.startswith("whatsapp:"):
            sender = sender[len("whatsapp:"):]
        if not _phone(sender):
            sender = ""
        else:
            sender = "whatsapp:" + sender
        recipient = "whatsapp:" + recipient.strip()
    elif not _phone(sender):
        sender = ""
    if not sender:
        return {
            "success": False, "status": "provider_unconfigured",
            "provider": "twilio", "provider_contacted": False,
            "error": sender_env + " must contain an enabled E.164 sender number.",
        }
    credentials = _credentials()
    if credentials is None:
        return _request("POST", "/Accounts/invalid/Messages.json")
    sid = credentials[0]
    result = _request(
        "POST", "/Accounts/" + sid + "/Messages.json",
        {"To": recipient.strip(), "From": sender, "Body": message},
    )
    result["operation"] = operation
    if result.get("success"):
        data = result.pop("data", {})
        result["status"] = "accepted"
        result["message_sid"] = data.get("sid")
        result["provider_status"] = data.get("status")
        result["delivery_note"] = "Provider acceptance is not proof of delivery."
    return result
'''

    env = files[".env.example"]
    additions = (
        "CLIENT_TWILIO_ACCOUNT_SID=AC00000000000000000000000000000000\n"
        "CLIENT_TWILIO_AUTH_TOKEN=replace-with-client-owned-twilio-auth-token\n"
        "CLIENT_TWILIO_FROM=+15551234567\n"
        "CLIENT_TWILIO_WHATSAPP_FROM=+15551234567\n"
    )
    if "CLIENT_TWILIO_ACCOUNT_SID=" not in env:
        files[".env.example"] = env + additions

    readme = files["README.md"]
    section = """

## Twilio SMS and WhatsApp integration

This adapter is included only when Twilio is explicitly listed in the project
integrations. Configure CLIENT_TWILIO_ACCOUNT_SID, CLIENT_TWILIO_AUTH_TOKEN,
and the enabled sender number for each required channel in the client-owned
.env file. Use the client's own Twilio account and never place credentials in
workflow payloads, source files, or task results.

The allowlisted twilio_messaging workflow task supports local prepare,
read-only account test_connection, and outbound send for SMS or WhatsApp.
Inbound receive is deliberately unsupported until a separate webhook endpoint
and Twilio signature verification are deployed. Sending requires the workflow's
normal human-approval controls. The adapter uses fixed HTTPS Twilio API paths,
account-scoped credentials, fixed methods, no redirects, bounded timeouts and
response sizes. It returns provider acceptance metadata only; acceptance does
not prove final message delivery. Delivery callbacks and status reconciliation
are not included.
"""
    if "## Twilio SMS and WhatsApp integration" not in readme:
        files["README.md"] = readme + section
