"""Durable approval requests and decisions for capability lifecycle actions.

This ledger records scoped human decisions and prevents replay or mutation of
completed requests. It is not an identity provider: callers must authenticate
the approver before invoking decide().
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import hmac
from pathlib import Path
import re
import tempfile
import threading
import uuid
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ApprovalRequest:
    request_id: str
    action: str
    target: str
    version: str
    artifact_digest: str
    requested_by: str
    requested_at: str
    expires_at: str
    status: str = "pending"
    decided_by: Optional[str] = None
    decided_at: Optional[str] = None
    decision_reason: str = ""
    metadata_json: str = "{}"
    registered_at: Optional[str] = None
    registered_by: Optional[str] = None
    signature: str = ""

    @property
    def metadata(self) -> Dict[str, Any]:
        value = json.loads(self.metadata_json)
        return value if isinstance(value, dict) else {}


class ApprovalManager:
    """Persist immutable, digest-bound approval requests and human decisions."""

    name = "approval_manager"
    SCHEMA_VERSION = 1
    ALLOWED_ACTIONS = {
        "register_implementation",
        "replace_implementation",
        "rollback_implementation",
    }
    DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")

    def __init__(
        self,
        storage_path: Optional[Path] = None,
        *,
        request_ttl_hours: int = 24,
        approver_token: Optional[str] = None,
        approver_id: Optional[str] = None,
    ) -> None:
        if request_ttl_hours < 1 or request_ttl_hours > 168:
            raise ValueError("Approval request lifetime must be between 1 and 168 hours.")

        self.storage_path = (
            Path(storage_path).expanduser()
            if storage_path is not None
            else Path(__file__).resolve().parents[2]
            / "runtime"
            / "upgrade_approvals.json"
        )
        if self.storage_path.is_symlink() or self.storage_path.parent.is_symlink():
            raise ValueError("Approval ledger path must not be a symbolic link.")
        self.request_ttl = timedelta(hours=request_ttl_hours)
        self._approver_token = (
            approver_token
            if approver_token is not None
            else os.getenv("AUTO_ENGINE_APPROVER_TOKEN", "")
        )
        self._approver_id = (
            approver_id
            if approver_id is not None
            else os.getenv("AUTO_ENGINE_APPROVER_ID", "")
        )
        self._lock = threading.RLock()
        self._requests: Dict[str, ApprovalRequest] = {}
        self._load()

    @staticmethod
    def _required(value: str, label: str) -> str:
        normalized = str(value).strip()
        if not normalized:
            raise ValueError(f"{label} cannot be empty.")
        if len(normalized) > 256:
            raise ValueError(f"{label} is too long.")
        return normalized

    def _record_signature(self, record: ApprovalRequest) -> str:
        if not self._approver_token:
            raise PermissionError(
                "Approval ledger signing key is not configured."
            )
        payload = asdict(record)
        payload.pop("signature", None)
        # Preserve compatibility with older schema-v1 records whose signed
        # payload predates these optional lifecycle metadata fields.
        if payload.get("metadata_json", "{}") == "{}":
            payload.pop("metadata_json", None)
        if payload.get("registered_at") is None:
            payload.pop("registered_at", None)
        if payload.get("registered_by") is None:
            payload.pop("registered_by", None)
        canonical = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hmac.new(
            self._approver_token.encode("utf-8"),
            canonical,
            hashlib.sha256,
        ).hexdigest()

    def _load(self) -> None:
        if not self.storage_path.exists():
            return
        if not self._approver_token:
            raise PermissionError(
                "Approval ledger cannot be verified without its configured signing key."
            )
        try:
            payload = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Persisted approval ledger is invalid.") from exc

        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != self.SCHEMA_VERSION
            or not isinstance(payload.get("requests"), list)
        ):
            raise ValueError("Unsupported approval ledger format.")

        loaded: Dict[str, ApprovalRequest] = {}
        for item in payload["requests"]:
            if not isinstance(item, dict):
                raise ValueError("Approval ledger contains an invalid record.")
            try:
                record = ApprovalRequest(**item)
            except TypeError as exc:
                raise ValueError("Approval ledger record schema is invalid.") from exc
            if record.request_id in loaded:
                raise ValueError("Approval ledger contains duplicate request IDs.")
            if record.action not in self.ALLOWED_ACTIONS:
                raise ValueError("Approval ledger contains an unsupported action.")
            if record.status not in {"pending", "approved", "rejected", "expired"}:
                raise ValueError("Approval ledger contains an invalid status.")
            if not self.DIGEST_PATTERN.fullmatch(record.artifact_digest):
                raise ValueError("Approval ledger contains an invalid artifact digest.")
            try:
                metadata = json.loads(record.metadata_json)
                if not isinstance(metadata, dict) or len(record.metadata_json.encode("utf-8")) > 16_384:
                    raise ValueError("Approval metadata is invalid or too large.")
            except (TypeError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError("Approval ledger metadata is invalid.") from exc
            if (record.registered_at is None) != (record.registered_by is None):
                raise ValueError("Approval registration marker is incomplete.")
            if record.registered_at is not None and (
                record.status != "approved"
                or record.action != "register_implementation"
            ):
                raise ValueError("Only approved implementation requests may be marked registered.")
            if not re.fullmatch(r"[0-9a-f]{64}", record.signature):
                raise ValueError("Approval ledger record signature is missing or invalid.")
            if not hmac.compare_digest(
                record.signature,
                self._record_signature(record),
            ):
                raise ValueError("Approval ledger integrity verification failed.")
            loaded[record.request_id] = record
        self._requests = loaded

    def _persist(self) -> None:
        path = self.storage_path
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Approval ledger path must not traverse symbolic links.")
        path.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "requests": [
                asdict(record)
                for record in sorted(
                    self._requests.values(),
                    key=lambda item: item.requested_at,
                )
            ],
        }
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=".approvals-",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary_path = Path(handle.name)
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

    def create_request(
        self,
        *,
        action: str,
        target: str,
        version: str,
        artifact_digest: str,
        requested_by: str = "system",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ApprovalRequest:
        """Create a pending request bound to one exact artifact digest."""

        if not self._approver_token or not self._approver_id:
            raise PermissionError(
                "Approval signing key and authorized operator must be configured."
            )
        if action not in self.ALLOWED_ACTIONS:
            raise ValueError("Unsupported approval action.")
        if not self.DIGEST_PATTERN.fullmatch(str(artifact_digest)):
            raise ValueError("A lowercase SHA-256 artifact digest is required.")

        metadata_value = metadata or {}
        if not isinstance(metadata_value, dict):
            raise ValueError("Approval metadata must be a JSON object.")
        try:
            metadata_json = json.dumps(
                metadata_value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Approval metadata must contain JSON-compatible values.") from exc
        if len(metadata_json.encode("utf-8")) > 16_384:
            raise ValueError("Approval metadata exceeds the configured size limit.")

        now = datetime.now(timezone.utc)
        record = ApprovalRequest(
            request_id=uuid.uuid4().hex,
            action=action,
            target=self._required(target, "Approval target"),
            version=self._required(version, "Artifact version"),
            artifact_digest=artifact_digest,
            requested_by=self._required(requested_by, "Requester"),
            requested_at=now.isoformat(),
            expires_at=(now + self.request_ttl).isoformat(),
            metadata_json=metadata_json,
        )
        record = ApprovalRequest(
            **{
                **asdict(record),
                "signature": self._record_signature(record),
            }
        )
        with self._lock:
            self._load()
            self._requests[record.request_id] = record
            self._persist()
        return record

    @property
    def authorized_approver_id(self) -> str:
        """Return the configured operator identity without exposing its secret."""
        return self._approver_id

    def authenticate_approver(self, token: str) -> bool:
        """Authenticate the single configured operator using the shared secret."""
        if not self._approver_token or not self._approver_id:
            return False
        return hmac.compare_digest(
            str(token).encode("utf-8"),
            self._approver_token.encode("utf-8"),
        )

    def decide(
        self,
        request_id: str,
        *,
        decision: str,
        decided_by: str,
        reason: str,
        approver_token: str,
    ) -> ApprovalRequest:
        """Record one explicit human decision; pending requests cannot be replayed."""

        normalized_decision = decision.strip().lower()
        if normalized_decision not in {"approved", "rejected"}:
            raise ValueError("Decision must be approved or rejected.")
        actor = self._required(decided_by, "Approver")
        decision_reason = self._required(reason, "Decision reason")
        if not self._approver_token or not self._approver_id:
            raise PermissionError(
                "No authorized approver is configured; approval is disabled."
            )
        if not self.authenticate_approver(approver_token):
            raise PermissionError("Approver authentication failed.")
        if actor != self._approver_id:
            raise PermissionError("Approver identity is not authorized.")

        with self._lock:
            self._load()
            current = self._requests.get(request_id)
            if current is None:
                raise KeyError("Approval request was not found.")
            if current.status != "pending":
                raise PermissionError("Approval request has already been decided.")
            now = datetime.now(timezone.utc)
            if now >= datetime.fromisoformat(current.expires_at):
                expired = ApprovalRequest(
                    **{
                        **asdict(current),
                        "status": "expired",
                    }
                )
                expired = ApprovalRequest(
                    **{
                        **asdict(expired),
                        "signature": self._record_signature(expired),
                    }
                )
                self._requests[request_id] = expired
                self._persist()
                raise PermissionError("Approval request has expired.")

            updated = ApprovalRequest(
                **{
                    **asdict(current),
                    "status": normalized_decision,
                    "decided_by": actor,
                    "decided_at": now.isoformat(),
                    "decision_reason": decision_reason,
                    "signature": "",
                }
            )
            updated = ApprovalRequest(
                **{
                    **asdict(updated),
                    "signature": self._record_signature(updated),
                }
            )
            self._requests[request_id] = updated
            self._persist()
            return updated

    def reload(self) -> None:
        """Reload and verify the durable ledger so other local processes are visible."""
        with self._lock:
            self._load()

    def mark_registered(
        self,
        request_id: str,
        *,
        registered_by: str,
    ) -> ApprovalRequest:
        """Record that the exact approved artifact was attached to a sandbox proxy."""
        actor = self._required(registered_by, "Registering operator")
        if actor != self._approver_id:
            raise PermissionError("Registering operator is not authorized.")
        with self._lock:
            self._load()
            current = self._requests.get(request_id)
            if current is None:
                raise KeyError("Approval request was not found.")
            if (
                current.status != "approved"
                or current.action != "register_implementation"
                or current.decided_by != actor
            ):
                raise PermissionError("Only the approving operator can register this approved request.")
            if current.registered_at is not None:
                if current.registered_by == actor:
                    return current
                raise PermissionError("Approval request is already registered.")
            updated = ApprovalRequest(
                **{
                    **asdict(current),
                    "registered_at": datetime.now(timezone.utc).isoformat(),
                    "registered_by": actor,
                    "signature": "",
                }
            )
            updated = ApprovalRequest(
                **{
                    **asdict(updated),
                    "signature": self._record_signature(updated),
                }
            )
            self._requests[request_id] = updated
            self._persist()
            return updated

    def get_request(self, request_id: str) -> Optional[ApprovalRequest]:
        with self._lock:
            self._load()
            return self._requests.get(request_id)

    def list_requests(
        self,
        *,
        status: Optional[str] = None,
    ) -> List[ApprovalRequest]:
        with self._lock:
            self._load()
            records = list(self._requests.values())
        if status is not None:
            records = [record for record in records if record.status == status]
        return sorted(records, key=lambda item: item.requested_at)

    def is_approved_for(
        self,
        request_id: str,
        *,
        action: str,
        target: str,
        version: str,
        artifact_digest: str,
        approved_by: Optional[str] = None,
    ) -> bool:
        """Check a completed decision against its exact requested scope and actor."""

        record = self.get_request(request_id)
        if record is None or record.status != "approved":
            return False
        if datetime.now(timezone.utc) >= datetime.fromisoformat(record.expires_at):
            return False
        return (
            record.action == action
            and record.target == target
            and record.version == version
            and record.artifact_digest == artifact_digest
            and (
                approved_by is None
                or record.decided_by == approved_by
            )
            and bool(record.decided_by)
            and bool(record.decided_at)
        )


approval_manager = ApprovalManager()
