"""Immutable, checksummed project snapshots with secret-field redaction."""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple


_SECRET_NAMES = {
    "password", "passwd", "secret", "credentials", "credential",
    "token", "api_key", "apikey", "access_key", "private_key",
    "authorization", "auth_token", "access_token", "refresh_token",
    "id_token", "bearer_token", "client_secret", "webhook_secret",
    "session_token", "secret_key",
}
_SECRET_SUFFIXES = (
    "_password", "_passwd", "_secret", "_token", "_api_key",
    "_access_key", "_private_key", "_authorization", "_credential",
)


def _is_secret_field(name: str) -> bool:
    normalized = re.sub(r"(?<!^)(?=[A-Z])", "_", str(name)).lower()
    return normalized in _SECRET_NAMES or normalized.endswith(_SECRET_SUFFIXES)


def redact_project_secrets(value: Any) -> Tuple[Any, List[str]]:
    """Return a JSON-safe copy with likely credential values replaced."""
    redacted: List[str] = []

    def visit(item: Any, path: str) -> Any:
        if isinstance(item, dict):
            output = {}
            for key, child in item.items():
                child_path = f"{path}.{key}" if path else str(key)
                if _is_secret_field(str(key)):
                    output[str(key)] = "__REDACTED__"
                    redacted.append(child_path)
                else:
                    output[str(key)] = visit(child, child_path)
            return output
        if isinstance(item, (list, tuple)):
            return [
                visit(child, f"{path}[{index}]")
                for index, child in enumerate(item)
            ]
        if isinstance(item, (str, int, float, bool)) or item is None:
            return item
        if hasattr(item, "isoformat"):
            return item.isoformat()
        return str(item)

    return visit(value, ""), redacted


class ProjectVersionStore:
    """Write immutable project snapshots and verify them on retrieval."""

    def __init__(self, base_dir: Path, registry: Any) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.registry = registry

    def _versions_dir(self, project_id: str) -> Path:
        if not project_id or Path(project_id).name != project_id:
            raise ValueError("Invalid project ID for version storage.")
        project_dir = self.base_dir / project_id
        if project_dir.is_symlink():
            raise ValueError("Project directory cannot be a symlink.")
        versions_dir = project_dir / "versions"
        if versions_dir.is_symlink():
            raise ValueError("Project versions directory cannot be a symlink.")
        resolved = versions_dir.resolve()
        if self.base_dir not in resolved.parents:
            raise ValueError("Project version path escapes the project store.")
        versions_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(versions_dir, 0o700)
        except OSError:
            pass
        return versions_dir

    def capture(
        self,
        snapshot: Dict[str, Any],
        *,
        change_note: str = "Project snapshot saved",
    ) -> Dict[str, Any]:
        project_id = str(snapshot.get("project_id") or "").strip()
        if not project_id:
            raise ValueError("Project ID is required for version capture.")

        sanitized, redacted_fields = redact_project_secrets(snapshot)
        encoded = json.dumps(
            sanitized,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        ).encode("utf-8")
        checksum = hashlib.sha256(encoded).hexdigest()
        versions_dir = self._versions_dir(project_id)
        filename = f"{checksum}.json"
        snapshot_file = versions_dir / filename

        if snapshot_file.exists():
            existing_bytes = snapshot_file.read_bytes()
            if hashlib.sha256(existing_bytes).hexdigest() != checksum:
                raise ValueError("Existing content-addressed project snapshot failed integrity verification.")
        else:
            temporary_file = versions_dir / f".{uuid.uuid4().hex}.tmp"
            try:
                temporary_file.write_bytes(encoded)
                try:
                    os.chmod(temporary_file, 0o600)
                except OSError:
                    pass
                temporary_file.replace(snapshot_file)
            finally:
                temporary_file.unlink(missing_ok=True)

        relative_path = snapshot_file.relative_to(self.base_dir).as_posix()
        return self.registry.record_project_version(
            project_id=project_id,
            snapshot_path=relative_path,
            sha256=checksum,
            stage=str(snapshot.get("current_stage") or ""),
            lifecycle_status=str(snapshot.get("status") or "active"),
            redacted_fields=redacted_fields,
            change_note=change_note,
        )

    def list_versions(
        self,
        project_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        return self.registry.list_project_versions(
            project_id,
            limit=limit,
            offset=offset,
        )

    def read_version(self, project_id: str, version_number: int) -> Dict[str, Any]:
        record = self.registry.get_project_version(project_id, version_number)
        if record is None:
            raise FileNotFoundError(
                f"Project version {version_number} was not found."
            )

        relative = Path(record["snapshot_path"])
        if (
            relative.is_absolute()
            or len(relative.parts) != 3
            or relative.parts[0] != project_id
            or relative.parts[1] != "versions"
            or relative.suffix != ".json"
        ):
            raise ValueError("Invalid project version storage reference.")
        project_dir = self.base_dir / project_id
        versions_dir = project_dir / "versions"
        raw_snapshot_file = self.base_dir / relative
        if project_dir.is_symlink() or versions_dir.is_symlink() or raw_snapshot_file.is_symlink():
            raise ValueError("Project version storage cannot contain symlinks.")
        snapshot_file = raw_snapshot_file.resolve()
        if self.base_dir not in snapshot_file.parents:
            raise ValueError("Project version path escapes the project store.")
        if not snapshot_file.is_file():
            raise FileNotFoundError("Project version snapshot is unavailable.")

        encoded = snapshot_file.read_bytes()
        if hashlib.sha256(encoded).hexdigest() != record["sha256"]:
            raise ValueError("Project version checksum verification failed.")
        snapshot = json.loads(encoded.decode("utf-8"))
        if not isinstance(snapshot, dict) or snapshot.get("project_id") != project_id:
            raise ValueError("Project version identity verification failed.")
        return {"version": record, "snapshot": snapshot}
