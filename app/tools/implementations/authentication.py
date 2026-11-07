"""Safe local authentication and authorization implementation."""

from __future__ import annotations

import hmac
from typing import Any, Dict


SUPPORTED_OPERATIONS = {
    "authenticate",
    "authorize",
}


def execute_authentication(**kwargs: Any) -> Dict[str, Any]:
    """Validate supplied authentication/authorization data locally.

    Secrets are compared but never returned or persisted.
    No external identity provider is contacted.
    """

    operation = str(kwargs.get("operation", "")).strip().lower()

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported authentication operation: {operation}")

    if operation == "authenticate":
        supplied_token = kwargs.get("token")
        expected_token = kwargs.get("expected_token")

        if not isinstance(supplied_token, str) or not supplied_token:
            return {
                "success": False,
                "authenticated": False,
                "status": "failed",
                "error": "A token is required.",
            }

        if not isinstance(expected_token, str) or not expected_token:
            return {
                "success": False,
                "authenticated": False,
                "status": "failed",
                "error": "An expected token is required.",
            }

        authenticated = hmac.compare_digest(
            supplied_token,
            expected_token,
        )

        return {
            "success": authenticated,
            "authenticated": authenticated,
            "status": "authenticated" if authenticated else "rejected",
            "execution_mode": "local_reference",
            "credentials_returned": False,
            "provider_contacted": False,
        }

    role = kwargs.get("role")
    required_permission = kwargs.get("permission")
    permissions = kwargs.get("permissions", [])

    if not isinstance(role, str) or not role.strip():
        return {
            "success": False,
            "authorized": False,
            "status": "failed",
            "error": "A role is required.",
        }

    if not isinstance(required_permission, str) or not required_permission.strip():
        return {
            "success": False,
            "authorized": False,
            "status": "failed",
            "error": "A permission is required.",
        }

    if not isinstance(permissions, (list, tuple, set)):
        raise ValueError("permissions must be a list, tuple, or set.")

    authorized = required_permission in permissions

    return {
        "success": authorized,
        "authorized": authorized,
        "status": "authorized" if authorized else "forbidden",
        "execution_mode": "local_reference",
        "role": role,
        "permission": required_permission,
        "credentials_returned": False,
        "provider_contacted": False,
    }


def register_authentication_implementation(executor: Any) -> None:
    """Register authentication and authorization implementation."""

    executor.register_implementation(
        "authentication",
        execute_authentication,
    )
