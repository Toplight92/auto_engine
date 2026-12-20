"""Host-side broker for tightly scoped external API requests.

Generated code runs without network access or provider secrets. It can request
only bounded HTTPS operations through this broker, which enforces the
capability contract before opening a pinned connection.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional
from urllib.parse import unquote, urlsplit
import os
import re
import ssl

from app.upgrade.research_provider import (
    SafeHttpsFetchAdapter,
    _PinnedHTTPSConnection,
)


class CapabilityExecutionBroker:
    """Enforce domain, method, credential and size boundaries for API calls."""

    name = "capability_execution_broker"
    ALIAS_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
    ALLOWED_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
    SAFE_RESPONSE_HEADERS = {
        "content-type",
        "etag",
        "last-modified",
        "location",
        "retry-after",
    }
    BLOCKED_REQUEST_HEADERS = {
        "authorization",
        "cookie",
        "proxy-authorization",
        "host",
        "connection",
        "content-length",
        "transfer-encoding",
    }
    MAX_URL_CHARS = 4096
    MAX_BODY_BYTES = 64 * 1024
    MAX_RESPONSE_BYTES = 1_000_000
    MAX_HEADERS = 24
    MAX_HEADER_VALUE_CHARS = 4096

    def __init__(
        self,
        *,
        allowed_domains: List[str],
        allowed_endpoints: List[str],
        permissions: List[str],
        credential_refs: Optional[List[str]] = None,
        credential_headers: Optional[Dict[str, str]] = None,
        credential_prefixes: Optional[Dict[str, str]] = None,
        credential_provider: Optional[Callable[[str], Optional[str]]] = None,
        connection_factory: Optional[Callable[..., Any]] = None,
        timeout_seconds: int = 12,
    ) -> None:
        if timeout_seconds < 1 or timeout_seconds > 30:
            raise ValueError("Broker timeout must be between 1 and 30 seconds.")
        self.allowed_domains = {
            self._normalize_domain(item) for item in allowed_domains
        }
        if not self.allowed_domains:
            raise ValueError("At least one exact external domain is required.")
        self.allowed_endpoints: Dict[str, List[re.Pattern[str]]] = {}
        for endpoint in allowed_endpoints:
            try:
                parsed_endpoint = urlsplit(str(endpoint).strip())
                endpoint_host = (
                    parsed_endpoint.hostname.encode("idna").decode("ascii").lower().rstrip(".")
                    if parsed_endpoint.hostname else ""
                )
                endpoint_port = parsed_endpoint.port
            except (ValueError, UnicodeError):
                raise ValueError("External endpoint allowlist entry is invalid.")
            endpoint_path = parsed_endpoint.path or ""
            segments = endpoint_path.strip("/").split("/") if endpoint_path else []
            if (
                parsed_endpoint.scheme.lower() != "https"
                or not endpoint_host
                or endpoint_host not in self.allowed_domains
                or parsed_endpoint.username
                or parsed_endpoint.password
                or endpoint_port not in (None, 443)
                or parsed_endpoint.query
                or parsed_endpoint.fragment
                or not endpoint_path.startswith("/")
                or endpoint_path.startswith("//")
                or endpoint_path.endswith("/")
                or not segments
                or any(
                    segment in {"", ".", ".."}
                    or not re.fullmatch(
                        r"[A-Za-z0-9._~-]+|\{[a-z][a-z0-9_]{0,63}\}",
                        segment,
                    )
                    for segment in segments
                )
                or "%" in endpoint_path
                or "*" in endpoint_path
            ):
                raise ValueError(
                    "External endpoints must be HTTPS route templates on allowlisted domains."
                )
            route_pattern = "^" + "/".join(
                "[^/]+" if re.fullmatch(r"\{[a-z][a-z0-9_]{0,63}\}", segment)
                else re.escape(segment)
                for segment in segments
            ) + "$"
            self.allowed_endpoints.setdefault(endpoint_host, []).append(
                re.compile(route_pattern)
            )
        if not self.allowed_endpoints:
            raise ValueError("At least one exact HTTPS API endpoint path is required.")
        self.permissions = set(permissions)
        if not self.permissions.issubset(
            {"read", "draft", "external_read", "external_write"}
        ):
            raise ValueError("Broker received an unsupported permission scope.")
        self.credential_refs = set(credential_refs or [])
        if any(not self.ALIAS_PATTERN.fullmatch(item) for item in self.credential_refs):
            raise ValueError("Credential references must be safe aliases.")

        blocked_credential_headers = {
            "cookie", "set-cookie", "host", "proxy-authorization",
            "connection", "content-length", "transfer-encoding",
            "proxy-connection", "upgrade", "te", "trailer",
        }
        self.credential_headers: Dict[str, str] = {}
        used_headers = set()
        for alias, header_name in (credential_headers or {}).items():
            normalized_alias = str(alias).strip().lower()
            candidate_header = str(header_name).strip()
            normalized_header = candidate_header.lower()
            if (
                normalized_alias not in self.credential_refs
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,63}", candidate_header)
                or normalized_header in blocked_credential_headers
                or normalized_header in used_headers
            ):
                raise ValueError("Credential header mappings must reference declared aliases and safe unique headers.")
            self.credential_headers[normalized_alias] = candidate_header
            used_headers.add(normalized_header)

        self.credential_prefixes: Dict[str, str] = {}
        for alias, prefix in (credential_prefixes or {}).items():
            normalized_alias = str(alias).strip().lower()
            if (
                normalized_alias not in self.credential_refs
                or not isinstance(prefix, str)
                or len(prefix) > 64
                or "\r" in prefix
                or "\n" in prefix
            ):
                raise ValueError("Credential prefixes must be bounded and reference declared aliases.")
            self.credential_prefixes[normalized_alias] = prefix

        self.credential_provider = credential_provider or self._environment_credential
        self.connection_factory = connection_factory or _PinnedHTTPSConnection
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _normalize_domain(value: str) -> str:
        domain = str(value).strip().lower().rstrip(".")
        if not domain or "*" in domain or "/" in domain or ":" in domain:
            raise ValueError("External domains must be exact hostnames.")
        return domain.encode("idna").decode("ascii")

    @staticmethod
    def _environment_credential(alias: str) -> Optional[str]:
        variable = "AUTO_ENGINE_CREDENTIAL_" + alias.upper()
        return os.getenv(variable)

    def handle(
        self,
        action: str,
        *,
        write_authorized: bool = False,
        **params: Any,
    ) -> Dict[str, Any]:
        """Execute one policy-checked HTTPS request on behalf of generated code."""
        if action != "http_request":
            raise PermissionError("The requested host action is not supported.")

        method = str(params.get("method", "GET")).strip().upper()
        if method not in self.ALLOWED_METHODS:
            raise PermissionError("The requested HTTP method is not allowed.")

        is_read = method in {"GET", "HEAD"}
        if is_read and "external_read" not in self.permissions:
            raise PermissionError("The capability contract does not permit external reads.")
        if not is_read:
            if "external_write" not in self.permissions:
                raise PermissionError("The capability contract does not permit external writes.")
            if not write_authorized:
                raise PermissionError("A human-approved execution is required for external writes.")

        url = params.get("url")
        if not isinstance(url, str) or not url.strip() or len(url) > self.MAX_URL_CHARS:
            raise ValueError("A bounded HTTPS URL is required.")
        parsed = urlsplit(url.strip())
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.fragment
        ):
            raise PermissionError("Only credential-free HTTPS URLs without fragments are allowed.")
        host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        if host not in self.allowed_domains:
            raise PermissionError("The requested host is outside the verified domain allowlist.")
        port = parsed.port or 443
        if port != 443:
            raise PermissionError("Only the standard HTTPS port is permitted.")
        request_path = parsed.path or "/"
        decoded_request_path = unquote(request_path)
        if (
            "\\" in decoded_request_path
            or any(part in {".", ".."} for part in decoded_request_path.split("/"))
            or re.search(r"%(?:2e|2f|5c)", request_path, re.IGNORECASE)
            or re.search(r"%(?:2e|2f|5c)", decoded_request_path, re.IGNORECASE)
        ):
            raise PermissionError("The requested API path contains an unsafe path component.")
        allowed_patterns = self.allowed_endpoints.get(host, [])
        if not any(
            pattern.fullmatch(decoded_request_path.lstrip("/"))
            for pattern in allowed_patterns
        ):
            raise PermissionError("The requested API path is outside the capability endpoint allowlist.")
        pinned_ip = SafeHttpsFetchAdapter._resolve_public_ip(host, port)

        raw_headers = params.get("headers", {})
        if not isinstance(raw_headers, dict) or len(raw_headers) > self.MAX_HEADERS:
            raise ValueError("Request headers must be a bounded object.")
        headers: Dict[str, str] = {}
        for key, value in raw_headers.items():
            name = str(key).strip()
            normalized_name = name.lower()
            if (
                not name
                or normalized_name in self.BLOCKED_REQUEST_HEADERS
                or any(
                    fragment in normalized_name
                    for fragment in ("authorization", "auth", "cookie", "token", "api-key", "secret", "credential")
                )
                or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", name)
            ):
                raise PermissionError("A request header is not permitted.")
            if not isinstance(value, str) or len(value) > self.MAX_HEADER_VALUE_CHARS:
                raise ValueError("Request header values must be bounded strings.")
            headers[name] = value

        credential_ref = params.get("credential_ref")
        if credential_ref is not None:
            if not isinstance(credential_ref, str) or credential_ref not in self.credential_refs:
                raise PermissionError("The credential reference is not authorized by the capability contract.")
            token = self.credential_provider(credential_ref)
            if not isinstance(token, str) or not token.strip():
                raise PermissionError("The configured credential is unavailable.")
            header_name = self.credential_headers.get(credential_ref, "Authorization")
            default_prefix = "Bearer " if header_name.lower() == "authorization" else ""
            prefix = self.credential_prefixes.get(credential_ref, default_prefix)
            headers[header_name] = prefix + token.strip()

        body = params.get("body")
        if body is None:
            body_bytes = None
        elif isinstance(body, str):
            body_bytes = body.encode("utf-8")
        elif isinstance(body, bytes):
            body_bytes = body
        else:
            raise ValueError("Request body must be text or bytes.")
        if body_bytes is not None and len(body_bytes) > self.MAX_BODY_BYTES:
            raise ValueError("Request body exceeds the configured size limit.")
        if is_read and body_bytes is not None:
            raise ValueError("Read-only requests cannot include a request body.")

        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        connection = self.connection_factory(
            host,
            port=port,
            pinned_ip=pinned_ip,
            timeout=self.timeout_seconds,
            context=ssl.create_default_context(),
        )
        try:
            request_headers = {"Host": host, "User-Agent": "AutoEngineCapability/1.0"}
            request_headers.update(headers)
            connection.request(
                method,
                path,
                body=body_bytes,
                headers=request_headers,
            )
            response = connection.getresponse()
            response_body = response.read(self.MAX_RESPONSE_BYTES + 1)
            if len(response_body) > self.MAX_RESPONSE_BYTES:
                raise ValueError("External response exceeds the configured size limit.")
            response_headers = {
                key.lower(): value
                for key, value in response.getheaders()
                if key.lower() in self.SAFE_RESPONSE_HEADERS
            }
            return {
                "status_code": int(response.status),
                "headers": response_headers,
                "body": response_body.decode("utf-8", errors="replace"),
            }
        finally:
            connection.close()
