"""Controlled HTTP API tool implementation for Auto Engine."""

from __future__ import annotations

import ipaddress
import socket
from typing import Any, Dict
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


ALLOWED_SCHEMES = {"http", "https"}

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}

BLOCKED_IPS = {
    "169.254.169.254",
    "100.100.100.200",
}

MAX_REDIRECTS = 5


def _blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True when an IP belongs to a blocked network range."""

    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _validate_destination(url: str) -> None:
    """Reject unsafe HTTP destinations before any network request is made."""

    parsed = urlparse(url.strip())

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise ValueError("Only HTTP and HTTPS URLs are supported.")

    if not parsed.hostname:
        raise ValueError("HTTP URL must include a hostname.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("HTTP credentials embedded in URLs are not allowed.")

    hostname = parsed.hostname.strip().lower().rstrip(".")

    if hostname in BLOCKED_HOSTNAMES:
        raise ValueError("HTTP destination is not allowed.")

    if hostname in BLOCKED_IPS:
        raise ValueError("HTTP destination is not allowed.")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None

    if ip is not None:
        if _blocked_ip(ip):
            raise ValueError(
                "HTTP destination resolves to a blocked network address."
            )
        return

    try:
        addresses = socket.getaddrinfo(
            hostname,
            parsed.port or (443 if parsed.scheme.lower() == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as exc:
        raise ValueError(
            "HTTP destination hostname could not be resolved."
        ) from exc

    if not addresses:
        raise ValueError("HTTP destination hostname could not be resolved.")

    for address in addresses:
        resolved_ip = ipaddress.ip_address(address[4][0])

        if _blocked_ip(resolved_ip):
            raise ValueError(
                "HTTP destination resolves to a blocked network address."
            )


class _NoRedirectHandler(HTTPRedirectHandler):
    """Prevent urllib from automatically following redirects."""

    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        """Reject automatic redirects so every destination can be validated."""

        raise HTTPError(
            req.full_url,
            code,
            "Redirect blocked; destination requires explicit validation.",
            headers,
            None,
        )


_HTTP_OPENER = build_opener(_NoRedirectHandler)


def _redirect_location(headers: Any) -> str | None:
    """Extract a redirect target from response headers."""

    location = headers.get("Location") if headers is not None else None

    if not location:
        return None

    return str(location)


def http_api(
    url: str,
    method: str = "GET",
    headers: Dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 10,
) -> Dict[str, Any]:
    """Perform a controlled outbound HTTP request."""

    if not url.strip():
        raise ValueError("URL cannot be empty.")

    method = method.upper().strip()
    allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}

    if method not in allowed_methods:
        raise ValueError(f"Unsupported HTTP method: {method}")

    if timeout <= 0:
        raise ValueError("Timeout must be greater than zero.")

    current_url = url.strip()
    redirect_count = 0

    while True:
        _validate_destination(current_url)

        request = Request(
            url=current_url,
            data=body,
            headers=headers or {},
            method=method,
        )

        try:
            with _HTTP_OPENER.open(request, timeout=timeout) as response:
                response_body = response.read()

                return {
                    "success": True,
                    "status_code": response.status,
                    "headers": dict(response.headers.items()),
                    "body": response_body.decode(
                        "utf-8",
                        errors="replace",
                    ),
                }

        except HTTPError as exc:
            try:
                exc.close()
            except Exception:
                pass

            if exc.code not in {301, 302, 303, 307, 308}:
                return {
                    "success": False,
                    "status_code": exc.code,
                    "error": f"HTTP error: {exc.reason}",
                }

            location = _redirect_location(exc.headers)

            if not location:
                return {
                    "success": False,
                    "status_code": exc.code,
                    "error": "HTTP redirect did not provide a destination.",
                }

            redirect_count += 1

            if redirect_count > MAX_REDIRECTS:
                return {
                    "success": False,
                    "status_code": exc.code,
                    "error": "Maximum HTTP redirect limit exceeded.",
                }

            current_url = location

            continue

        except URLError as exc:
            return {
                "success": False,
                "error": f"URL error: {exc.reason}",
            }


def register_http_api_implementation(executor: Any) -> None:
    """Register the HTTP API implementation with a ToolExecutor."""

    executor.register_implementation(
        "http_api",
        http_api,
    )
