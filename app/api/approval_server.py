"""Loopback-only HTTP interface for reviewing and deciding upgrade approvals."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlsplit

from app.upgrade.approval_manager import (
    ApprovalManager,
    approval_manager,
)
from app.upgrade.coordinator import UpgradeCoordinator


class ApprovalRequestHandler(BaseHTTPRequestHandler):
    """Small authenticated API; the approval secret is accepted only in headers."""

    approvals: ApprovalManager = approval_manager
    coordinator: Optional[UpgradeCoordinator] = None
    runtime_image: str = ""
    MAX_BODY_BYTES = 8192

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        header = self.headers.get("Authorization", "")
        scheme, separator, token = header.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not token.strip()
            or not self.approvals.authenticate_approver(token.strip())
        ):
            self._send_json(401, {"error": "Authentication required."})
            return None
        return token.strip()

    @staticmethod
    def _public_record(record) -> Dict[str, Any]:
        return {
            "request_id": record.request_id,
            "action": record.action,
            "target": record.target,
            "version": record.version,
            "artifact_digest": record.artifact_digest,
            "requested_by": record.requested_by,
            "requested_at": record.requested_at,
            "expires_at": record.expires_at,
            "status": record.status,
            "decided_by": record.decided_by,
            "decided_at": record.decided_at,
            "decision_reason": record.decision_reason,
        }

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"ok": True, "service": "approval_api"})
            return

        if parsed.path != "/approvals":
            self._send_json(404, {"error": "Not found."})
            return

        if self._authorized() is None:
            return

        query = parse_qs(parsed.query)
        status = query.get("status", ["pending"])[0]
        if status not in {"pending", "approved", "rejected", "expired"}:
            self._send_json(400, {"error": "Invalid approval status filter."})
            return

        records = self.approvals.list_requests(status=status)
        self._send_json(
            200,
            {"requests": [self._public_record(item) for item in records]},
        )

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        parts = parsed.path.split("/")
        if len(parts) != 4 or parts[1] != "approvals":
            self._send_json(404, {"error": "Not found."})
            return

        token = self._authorized()
        if token is None:
            return

        if parts[3] == "register":
            if self.coordinator is None or not self.runtime_image:
                self._send_json(
                    503,
                    {"error": "Approved implementation registration is not configured."},
                )
                return
            content_length = self.headers.get("Content-Length", "0")
            if content_length not in {"", "0"}:
                self._send_json(400, {"error": "Registration requests must not contain a body."})
                return
            try:
                implementation = self.coordinator.register_approved_request(
                    parts[2],
                    runtime_image=self.runtime_image,
                    registered_by=self.approvals.authorized_approver_id,
                )
            except KeyError:
                self._send_json(404, {"error": "Approval request was not found."})
                return
            except PermissionError as exc:
                self._send_json(409, {"error": str(exc)})
                return
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except (OSError, RuntimeError):
                self._send_json(503, {"error": "Approved implementation registration failed safely."})
                return
            self._send_json(
                200,
                {
                    "registered": True,
                    "tool_name": implementation.tool_name,
                    "status": "enabled_requires_approval",
                },
            )
            return

        if parts[3] != "decision":
            self._send_json(404, {"error": "Not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"error": "Content-Length is required."})
            return

        if content_length < 1 or content_length > self.MAX_BODY_BYTES:
            self._send_json(413, {"error": "Request body size is invalid."})
            return

        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"error": "Content-Type must be application/json."})
            return

        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return

        if (
            not isinstance(payload, dict)
            or set(payload) != {"decision", "reason"}
            or not isinstance(payload["decision"], str)
            or not isinstance(payload["reason"], str)
        ):
            self._send_json(
                400,
                {"error": "Body must contain only string fields: decision and reason."},
            )
            return

        try:
            record = self.approvals.decide(
                parts[2],
                decision=payload["decision"],
                decided_by=self.approvals.authorized_approver_id,
                reason=payload["reason"],
                approver_token=token,
            )
        except KeyError:
            self._send_json(404, {"error": "Approval request was not found."})
            return
        except PermissionError as exc:
            self._send_json(409, {"error": str(exc)})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        self._send_json(200, {"request": self._public_record(record)})

    def log_message(self, format: str, *args: Any) -> None:
        """Avoid logging authorization headers or request bodies."""
        return


class ApprovalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_approval_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    manager: ApprovalManager = approval_manager,
    coordinator: Optional[UpgradeCoordinator] = None,
    runtime_image: Optional[str] = None,
) -> ApprovalHTTPServer:
    """Create a loopback-only approval API server.

    Remote exposure is intentionally rejected. If remote access is required,
    terminate TLS and authenticate at a separately reviewed reverse proxy.
    """

    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Approval API may bind only to loopback addresses.")
    if not isinstance(port, int) or port < 0 or port > 65535:
        raise ValueError("Approval API port must be between 0 and 65535.")

    if coordinator is None and manager is approval_manager:
        coordinator = UpgradeCoordinator()
    configured_runtime_image = (
        runtime_image
        if runtime_image is not None
        else os.getenv("AUTO_ENGINE_SANDBOX_IMAGE", "")
    )

    class BoundApprovalRequestHandler(ApprovalRequestHandler):
        approvals = manager
        runtime_image = configured_runtime_image

    BoundApprovalRequestHandler.coordinator = coordinator
    return ApprovalHTTPServer((host, port), BoundApprovalRequestHandler)


if __name__ == "__main__":
    server = create_approval_server()
    print(f"Approval API listening on http://127.0.0.1:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
