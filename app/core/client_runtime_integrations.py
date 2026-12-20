"""Generate provider-specific integration adapters for standalone client runtimes."""

from __future__ import annotations


def apply_client_runtime_integrations(
    files: dict[str, str], integration_names: list[str]
) -> None:
    """Add only explicitly requested, supported provider adapters."""
    normalized = {
        item.strip().casefold()
        for item in integration_names
        if isinstance(item, str) and item.strip()
    }
    if "hubspot" not in normalized:
        return

    files["integrations.py"] = r'''"""Client-owned HubSpot CRM adapter; no Auto Engine dependency."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_HOST = "https://api.hubapi.com"
CONTACTS_PATH = "/crm/v3/objects/contacts"
TOKEN_ENV = "CLIENT_HUBSPOT_ACCESS_TOKEN"
class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirectHandler)
MAX_RESPONSE_BYTES = 1_000_000
SUPPORTED_OPERATIONS = {
    "prepare", "test_connection", "create_contact",
    "get_contact", "list_contacts", "update_contact",
}


def _properties(value):
    if not isinstance(value, dict) or not value:
        raise ValueError("A non-empty properties object is required.")
    if any(not isinstance(key, str) or not key.strip() for key in value):
        raise ValueError("Contact property names must be non-empty strings.")
    if any(isinstance(item, (dict, list)) for item in value.values()):
        raise ValueError("Contact property values must be scalar values.")
    return value


def _request(method, path, payload=None):
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        return {
            "success": False, "status": "provider_unconfigured",
            "provider": "hubspot", "provider_contacted": False,
            "error": TOKEN_ENV + " is not configured.",
        }
    if not isinstance(path, str) or not path.startswith(CONTACTS_PATH):
        raise ValueError("HubSpot path is outside the contacts API allowlist.")
    if method not in {"GET", "POST", "PATCH"}:
        raise ValueError("HubSpot method is not allowed.")
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        API_HOST + path, data=body, method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with _OPENER.open(request, timeout=15) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            status_code = response.status
    except HTTPError as exc:
        return {
            "success": False, "status": "provider_rejected",
            "provider": "hubspot", "provider_contacted": True,
            "status_code": exc.code, "error": "HubSpot rejected the request.",
        }
    except (URLError, TimeoutError, OSError):
        return {
            "success": False, "status": "connection_failed",
            "provider": "hubspot", "provider_contacted": False,
            "error": "HubSpot could not be reached.",
        }
    if len(raw) > MAX_RESPONSE_BYTES:
        return {
            "success": False, "status": "response_too_large",
            "provider": "hubspot", "provider_contacted": True,
            "status_code": status_code,
            "error": "HubSpot response exceeded the configured size limit.",
        }
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeError, json.JSONDecodeError):
        return {
            "success": False, "status": "invalid_provider_response",
            "provider": "hubspot", "provider_contacted": True,
            "status_code": status_code, "error": "HubSpot returned invalid JSON.",
        }
    return {
        "success": True, "status": "connected", "provider": "hubspot",
        "provider_contacted": True, "status_code": status_code, "data": data,
    }


def execute_hubspot_crm(**kwargs):
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in SUPPORTED_OPERATIONS:
        return {
            "success": False, "status": "unsupported",
            "provider": "hubspot", "provider_contacted": False,
            "error": "Unsupported HubSpot CRM operation.",
        }
    if operation == "prepare":
        return {
            "success": True, "status": "prepared", "operation": operation,
            "provider": "hubspot", "provider_contacted": False,
        }
    if operation == "test_connection":
        result = _request("GET", CONTACTS_PATH + "?" + urlencode({"limit": 1}))
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "verified"
        return result
    if operation in {"create_contact", "update_contact"}:
        try:
            properties = _properties(kwargs.get("properties"))
        except ValueError as exc:
            return {
                "success": False, "status": "invalid_input",
                "provider": "hubspot", "provider_contacted": False,
                "error": str(exc),
            }
        if operation == "create_contact":
            result = _request("POST", CONTACTS_PATH, {"properties": properties})
        else:
            contact_id = str(kwargs.get("contact_id", "")).strip()
            if not contact_id or len(contact_id) > 128:
                return {
                    "success": False, "status": "invalid_input",
                    "provider": "hubspot", "provider_contacted": False,
                    "error": "A valid contact_id is required.",
                }
            result = _request(
                "PATCH", CONTACTS_PATH + "/" + quote(contact_id, safe=""),
                {"properties": properties},
            )
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "created" if operation == "create_contact" else "updated"
        return result
    if operation == "get_contact":
        contact_id = str(kwargs.get("contact_id", "")).strip()
        if not contact_id or len(contact_id) > 128:
            return {
                "success": False, "status": "invalid_input",
                "provider": "hubspot", "provider_contacted": False,
                "error": "A valid contact_id is required.",
            }
        result = _request("GET", CONTACTS_PATH + "/" + quote(contact_id, safe=""))
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "retrieved"
        return result
    try:
        limit = int(kwargs.get("limit", 20))
    except (TypeError, ValueError):
        limit = 0
    if not 1 <= limit <= 100:
        return {
            "success": False, "status": "invalid_input",
            "provider": "hubspot", "provider_contacted": False,
            "error": "limit must be an integer from 1 to 100.",
        }
    query = {"limit": limit}
    after = kwargs.get("after")
    if after is not None:
        if not isinstance(after, (str, int)) or not str(after).strip():
            return {
                "success": False, "status": "invalid_input",
                "provider": "hubspot", "provider_contacted": False,
                "error": "after must be a non-empty pagination cursor.",
            }
        query["after"] = str(after)
    result = _request("GET", CONTACTS_PATH + "?" + urlencode(query))
    result["operation"] = operation
    if result.get("success"):
        result["status"] = "listed"
    return result
'''

    env = files[".env.example"]
    if "CLIENT_HUBSPOT_ACCESS_TOKEN=" not in env:
        files[".env.example"] = env + "CLIENT_HUBSPOT_ACCESS_TOKEN=replace-with-client-owned-hubspot-private-app-token\n"

    readme = files["README.md"]
    section = """

## HubSpot CRM integration

This package includes a client-owned HubSpot contacts adapter because HubSpot
was explicitly listed in the project integrations. Configure
CLIENT_HUBSPOT_ACCESS_TOKEN in the client runtime .env using a HubSpot
private-app token with only the required CRM contact scopes. Never put the token
in workflow payloads, source files, task results, or project prompts.

The allowlisted hubspot_crm workflow task supports prepare,
test_connection, create_contact, get_contact, list_contacts, and
update_contact. Provider operations remain subject to the workflow's explicit
human-approval requirements. prepare makes no network request. Provider
errors are reported as failures, and the adapter never returns the token.
The adapter uses a fixed HTTPS HubSpot API host, fixed contacts API path,
bounded response size and request timeout; it does not accept arbitrary URLs,
methods, or provider hosts. A successful test_connection confirms API
authentication, not that every requested CRM workflow has been acceptance-tested.
"""
    if "## HubSpot CRM integration" not in readme:
        files["README.md"] = readme + section
