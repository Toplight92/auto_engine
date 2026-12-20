"""Twilio SMS and WhatsApp messaging integration for Auto Engine."""

from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Dict, Optional
from urllib.parse import urlencode

from app.tools.implementations.http_api import http_api

TWILIO_API = "https://api.twilio.com/2010-04-01"
_PHONE = re.compile(r"^\+[1-9][0-9]{7,14}$")
_SID = re.compile(r"^AC[0-9a-fA-F]{32}$")
MAX_MESSAGE_LENGTH = 1600


def _credentials() -> Optional[Dict[str, str]]:
    sid = os.getenv("AUTO_ENGINE_TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("AUTO_ENGINE_TWILIO_AUTH_TOKEN", "").strip()
    if not _SID.fullmatch(sid) or not token:
        return None
    return {"sid": sid, "token": token}


def _sender(channel: str) -> Optional[str]:
    key = (
        "AUTO_ENGINE_TWILIO_WHATSAPP_FROM"
        if channel == "whatsapp"
        else "AUTO_ENGINE_TWILIO_FROM"
    )
    value = os.getenv(key, "").strip()
    if channel == "whatsapp":
        if value.startswith("whatsapp:"):
            number = value[len("whatsapp:"):]
        else:
            number = value
        return "whatsapp:" + number if _PHONE.fullmatch(number) else None
    return value if _PHONE.fullmatch(value) else None


def messaging_configured() -> bool:
    """Return true only when credentials and at least one sender are configured."""
    return _credentials() is not None and any(
        _sender(channel) is not None for channel in ("sms", "whatsapp")
    )


def _recipient(value: Any, channel: str) -> Optional[str]:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if channel == "whatsapp" and value.startswith("whatsapp:"):
        value = value[len("whatsapp:"):]
    if not _PHONE.fullmatch(value):
        return None
    return "whatsapp:" + value if channel == "whatsapp" else value


def _auth_header(credentials: Dict[str, str]) -> str:
    raw = (credentials["sid"] + ":" + credentials["token"]).encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _request(url: str, credentials: Dict[str, str], method: str = "GET",
             fields: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    headers = {
        "Authorization": _auth_header(credentials),
        "Accept": "application/json",
    }
    body = None
    if fields is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(fields).encode("utf-8")
    return http_api(url, method=method, headers=headers, body=body, timeout=15)


def execute_messaging(**kwargs: Any) -> Dict[str, Any]:
    """Prepare locally or send via a configured Twilio account.

    Inbound receiving is deliberately unsupported until a verified webhook
    endpoint and signature-validation flow are implemented.
    """
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in {"prepare", "send", "test_connection", "receive"}:
        return {"success": False, "status": "unsupported",
                "provider": "twilio", "provider_contacted": False,
                "error": "Unsupported messaging operation."}

    if operation == "receive":
        return {"success": False, "status": "unsupported",
                "operation": operation, "provider": "twilio",
                "provider_contacted": False,
                "error": "Inbound messaging is not available until a verified webhook is configured."}

    channel = str(kwargs.get("channel", "sms")).strip().lower()
    if channel not in {"sms", "whatsapp"}:
        return {"success": False, "status": "invalid_input",
                "provider": "twilio", "provider_contacted": False,
                "error": "channel must be sms or whatsapp."}

    if operation in {"prepare", "send"}:
        message = kwargs.get("message")
        if not isinstance(message, str) or not message.strip():
            return {"success": False, "status": "invalid_input",
                    "provider": "twilio", "provider_contacted": False,
                    "error": "A non-empty message is required."}
        if len(message) > MAX_MESSAGE_LENGTH:
            return {"success": False, "status": "invalid_input",
                    "provider": "twilio", "provider_contacted": False,
                    "error": "Message exceeds the 1600-character limit."}

    recipient = None
    if operation == "send":
        recipient = _recipient(kwargs.get("recipient"), channel)
        if recipient is None:
            return {"success": False, "status": "invalid_input",
                    "provider": "twilio", "provider_contacted": False,
                    "error": "Recipient must be a valid international phone number in E.164 format."}

    if operation == "prepare":
        return {"success": True, "status": "prepared", "operation": operation,
                "channel": channel, "provider": "twilio",
                "provider_contacted": False,
                "message": "Message prepared locally; no provider was contacted."}

    credentials = _credentials()
    if credentials is None:
        return {"success": False, "status": "provider_unconfigured",
                "operation": operation, "provider": "twilio",
                "provider_contacted": False,
                "error": "Twilio account SID and auth token are not configured."}

    if operation == "test_connection":
        url = (TWILIO_API + "/Accounts/" + credentials["sid"] + ".json")
        response = _request(url, credentials)
        if not response.get("success"):
            status = "provider_rejected" if response.get("status_code") else "connection_failed"
            return {"success": False, "status": status, "operation": operation,
                    "provider": "twilio",
                    "provider_contacted": bool(response.get("status_code")),
                    "error": "Twilio account verification failed."}
        try:
            account = json.loads(response.get("body") or "{}")
        except (TypeError, ValueError):
            account = {}
        if account.get("status") != "active" or account.get("sid") != credentials["sid"]:
            return {"success": False, "status": "invalid_provider_response",
                    "operation": operation, "provider": "twilio",
                    "provider_contacted": True,
                    "error": "Twilio did not confirm an active account."}
        return {"success": True, "status": "verified", "operation": operation,
                "provider": "twilio", "provider_contacted": True,
                "message": "Twilio account connection verified."}

    sender = _sender(channel)
    if sender is None:
        return {"success": False, "status": "provider_unconfigured",
                "operation": operation, "provider": "twilio",
                "provider_contacted": False,
                "error": "A valid Twilio sender number is not configured for this channel."}

    url = (TWILIO_API + "/Accounts/" + credentials["sid"] + "/Messages.json")
    response = _request(url, credentials, method="POST", fields={
        "To": recipient,
        "From": sender,
        "Body": kwargs["message"],
    })
    if not response.get("success"):
        status = "provider_rejected" if response.get("status_code") else "connection_failed"
        return {"success": False, "status": status, "operation": operation,
                "provider": "twilio",
                "provider_contacted": bool(response.get("status_code")),
                "error": "Twilio did not accept the message."}
    try:
        payload = json.loads(response.get("body") or "{}")
    except (TypeError, ValueError):
        payload = {}
    message_sid = payload.get("sid")
    message_status = payload.get("status")
    if not isinstance(message_sid, str) or not message_sid.startswith("SM"):
        return {"success": False, "status": "invalid_provider_response",
                "operation": operation, "provider": "twilio",
                "provider_contacted": True,
                "error": "Twilio response did not contain a valid message identifier."}
    return {"success": True, "status": "accepted", "operation": operation,
            "provider": "twilio", "provider_contacted": True,
            "message_sid": message_sid, "message_status": message_status,
            "channel": channel}


def register_messaging_implementation(executor: Any) -> None:
    """Register Twilio messaging and expose readiness only after verification."""
    tool = executor.registry.get("messaging")
    configured = messaging_configured()
    if tool is not None:
        tool.metadata.update({
            "execution_status": "provider_configured" if configured else "provider_unconfigured",
            "backend": "twilio",
            "production_ready": "false",
            "integration_gap": (
                "Verify the Twilio account with an approved test_connection."
                if configured else
                "Configure Twilio credentials and at least one SMS or WhatsApp sender."
            ),
        })

    def implementation(**kwargs: Any) -> Dict[str, Any]:
        result = execute_messaging(**kwargs)
        if tool is not None:
            if result.get("status") == "verified":
                sender_ready = messaging_configured()
                tool.metadata.update({
                    "execution_status": "provider_verified",
                    "backend": "twilio",
                    "production_ready": "true" if sender_ready else "false",
                    "integration_gap": (
                        "" if sender_ready else
                        "Account verified, but configure at least one valid SMS or WhatsApp sender before production use."
                    ),
                })
            elif result.get("status") in {
                "provider_unconfigured", "provider_rejected",
                "connection_failed", "invalid_provider_response",
            }:
                tool.metadata.update({
                    "execution_status": (
                        "provider_unconfigured"
                        if result.get("status") == "provider_unconfigured"
                        else "provider_configured"
                    ),
                    "backend": "twilio",
                    "production_ready": "false",
                    "integration_gap": "Twilio account connection must be verified before production messaging.",
                })
        return result

    executor.register_implementation("messaging", implementation)
