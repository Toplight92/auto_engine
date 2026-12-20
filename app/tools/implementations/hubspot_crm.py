"""HubSpot CRM adapter with explicit provider and approval boundaries."""

from __future__ import annotations

import json
import os
from typing import Any, Dict
from urllib.parse import quote, urlencode

from app.tools.implementations.http_api import http_api

HUBSPOT_API = "https://api.hubapi.com"
CONTACTS_PATH = "/crm/v3/objects/contacts"
SUPPORTED_OPERATIONS = {
    "prepare", "test_connection", "create_contact",
    "get_contact", "list_contacts", "update_contact",
}


def hubspot_configured() -> bool:
    """Return whether a private-app token is configured in the runtime."""
    return bool(os.getenv("AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN", "").strip())


def _properties(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict) or not value:
        raise ValueError("A non-empty properties object is required.")
    if any(not isinstance(key, str) or not key.strip() for key in value):
        raise ValueError("Contact property names must be non-empty strings.")
    if any(isinstance(item, (dict, list)) for item in value.values()):
        raise ValueError("Contact property values must be scalar values.")
    return value


def _request(method: str, path: str, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    token = os.getenv("AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN", "").strip()
    if not token:
        return {
            "success": False,
            "status": "provider_unconfigured",
            "provider": "hubspot",
            "provider_contacted": False,
            "error": "HubSpot private-app access token is not configured.",
        }

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    response = http_api(
        HUBSPOT_API + path,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        body=body,
        timeout=15,
    )
    status_code = response.get("status_code")
    contacted = isinstance(status_code, int)
    if not response.get("success"):
        return {
            "success": False,
            "status": "provider_rejected" if contacted else "connection_failed",
            "provider": "hubspot",
            "provider_contacted": contacted,
            "status_code": status_code,
            "error": response.get("error", "HubSpot request failed."),
        }

    raw_body = response.get("body", "")
    try:
        data = json.loads(raw_body) if raw_body else {}
    except (TypeError, ValueError):
        return {
            "success": False,
            "status": "invalid_provider_response",
            "provider": "hubspot",
            "provider_contacted": True,
            "status_code": status_code,
            "error": "HubSpot returned a response that was not valid JSON.",
        }

    return {
        "success": True,
        "status": "connected",
        "provider": "hubspot",
        "provider_contacted": True,
        "status_code": status_code,
        "data": data,
    }


def execute_hubspot_crm(**kwargs: Any) -> Dict[str, Any]:
    """Execute a narrow set of HubSpot CRM contact operations."""
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    if operation not in SUPPORTED_OPERATIONS:
        return {
            "success": False,
            "status": "unsupported",
            "provider": "hubspot",
            "provider_contacted": False,
            "error": "Unsupported HubSpot CRM operation.",
        }

    if operation == "prepare":
        return {
            "success": True,
            "status": "prepared",
            "operation": operation,
            "provider": "hubspot",
            "provider_contacted": False,
            "message": "CRM request prepared locally; no provider was contacted.",
        }

    if operation == "test_connection":
        result = _request("GET", CONTACTS_PATH + "?" + urlencode({"limit": 1}))
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "verified"
            result["message"] = "HubSpot authenticated successfully and returned a contacts response."
        return result

    if operation == "create_contact":
        try:
            properties = _properties(kwargs.get("properties"))
        except ValueError as exc:
            return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": str(exc)}
        result = _request("POST", CONTACTS_PATH, {"properties": properties})
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "created"
        return result

    if operation == "update_contact":
        contact_id = str(kwargs.get("contact_id", "")).strip()
        if not contact_id:
            return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": "A contact_id is required."}
        try:
            properties = _properties(kwargs.get("properties"))
        except ValueError as exc:
            return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": str(exc)}
        result = _request("PATCH", CONTACTS_PATH + "/" + quote(contact_id, safe=""), {"properties": properties})
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "updated"
        return result

    if operation == "get_contact":
        contact_id = str(kwargs.get("contact_id", "")).strip()
        if not contact_id:
            return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": "A contact_id is required."}
        result = _request("GET", CONTACTS_PATH + "/" + quote(contact_id, safe=""))
        result["operation"] = operation
        if result.get("success"):
            result["status"] = "retrieved"
        return result

    try:
        limit = int(kwargs.get("limit", 20))
    except (TypeError, ValueError):
        return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": "limit must be an integer from 1 to 100."}
    if not 1 <= limit <= 100:
        return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": "limit must be an integer from 1 to 100."}
    query = {"limit": limit}
    after = kwargs.get("after")
    if after is not None:
        if not isinstance(after, (str, int)) or not str(after).strip():
            return {"success": False, "status": "invalid_input", "provider_contacted": False, "error": "after must be a non-empty pagination cursor."}
        query["after"] = str(after)
    result = _request("GET", CONTACTS_PATH + "?" + urlencode(query))
    result["operation"] = operation
    if result.get("success"):
        result["status"] = "listed"
    return result
