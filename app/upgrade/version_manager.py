"""Durable version and upgrade tracking for Auto Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, UTC
import json
import os
from pathlib import Path
import tempfile
from typing import Dict, List, Optional


@dataclass
class CapabilityVersion:
    """Track one capability version and its verified artifact, when present."""

    capability: str
    version: str
    status: str = "proposed"
    source: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    artifact_digest: Optional[str] = None
    artifact_path: Optional[str] = None


class VersionManager:
    """Track capability versions, optionally persisting them atomically."""

    name = "version_manager"
    SCHEMA_VERSION = 1

    def __init__(self, storage_path: Optional[Path] = None) -> None:
        self.storage_path = Path(storage_path).expanduser() if storage_path else None
        self._versions: Dict[str, List[CapabilityVersion]] = {}
        if self.storage_path is not None:
            if self.storage_path.is_symlink():
                raise ValueError("Version registry must not be a symbolic link.")
            if self.storage_path.parent.is_symlink():
                raise ValueError("Version registry directory must not be a symbolic link.")
            self._load()

    def _load(self) -> None:
        """Load and validate the persisted version registry."""

        assert self.storage_path is not None
        if not self.storage_path.exists():
            return

        try:
            payload = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Persisted capability version registry is invalid.") from exc

        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != self.SCHEMA_VERSION
            or not isinstance(payload.get("versions"), dict)
        ):
            raise ValueError("Unsupported capability version registry format.")

        allowed_fields = {
            "capability",
            "version",
            "status",
            "source",
            "notes",
            "created_at",
            "artifact_digest",
            "artifact_path",
        }
        loaded: Dict[str, List[CapabilityVersion]] = {}
        for capability, records in payload["versions"].items():
            if not isinstance(capability, str) or not capability.strip():
                raise ValueError("Version registry contains an invalid capability key.")
            if not isinstance(records, list):
                raise ValueError("Version registry capability entries must be lists.")

            normalized = capability.strip().lower()
            loaded_records = []
            for item in records:
                if not isinstance(item, dict) or set(item) - allowed_fields:
                    raise ValueError("Version registry contains an invalid version record.")
                if item.get("capability") != normalized:
                    raise ValueError("Version registry record identity is inconsistent.")
                if not isinstance(item.get("version"), str) or not item["version"].strip():
                    raise ValueError("Version registry contains an invalid version name.")
                if not isinstance(item.get("status", "proposed"), str):
                    raise ValueError("Version registry contains an invalid status.")
                if not isinstance(item.get("notes", []), list):
                    raise ValueError("Version registry notes must be a list.")
                loaded_records.append(CapabilityVersion(**item))
            loaded[normalized] = loaded_records

        self._versions = loaded

    def _persist(self) -> None:
        """Atomically persist the complete registry when storage is configured."""

        if self.storage_path is None:
            return

        path = self.storage_path
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Version registry path must not traverse symbolic links.")
        path.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "versions": {
                capability: [asdict(record) for record in records]
                for capability, records in sorted(self._versions.items())
            },
        }

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=".versions-",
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

    def register(
        self,
        capability: str,
        version: str,
        *,
        status: str = "proposed",
        source: Optional[str] = None,
        notes: Optional[List[str]] = None,
        artifact_digest: Optional[str] = None,
        artifact_path: Optional[str] = None,
    ) -> CapabilityVersion:
        """Register a new capability version."""

        capability = capability.strip().lower()
        version = version.strip()

        if not capability:
            raise ValueError("Capability cannot be empty.")
        if not version:
            raise ValueError("Version cannot be empty.")
        if artifact_digest is not None and (
            len(artifact_digest) != 64
            or any(char not in "0123456789abcdef" for char in artifact_digest)
        ):
            raise ValueError("Artifact digest must be a lowercase SHA-256 value.")

        record = CapabilityVersion(
            capability=capability,
            version=version,
            status=status,
            source=source,
            notes=list(notes or []),
            artifact_digest=artifact_digest,
            artifact_path=artifact_path,
        )

        self._versions.setdefault(capability, []).append(record)
        self._persist()
        return record

    def get_current(
        self,
        capability: str,
    ) -> Optional[CapabilityVersion]:
        """Return the most recently registered version."""

        capability = capability.strip().lower()
        versions = self._versions.get(capability, [])
        return versions[-1] if versions else None

    def list_versions(
        self,
        capability: Optional[str] = None,
    ) -> List[CapabilityVersion]:
        """Return tracked versions."""

        if capability is not None:
            return list(self._versions.get(capability.strip().lower(), []))

        result: List[CapabilityVersion] = []
        for versions in self._versions.values():
            result.extend(versions)
        return result

    def update_status(
        self,
        capability: str,
        version: str,
        status: str,
    ) -> bool:
        """Update the status of a tracked capability version."""

        capability = capability.strip().lower()
        for record in self._versions.get(capability, []):
            if record.version == version:
                record.status = status
                self._persist()
                return True
        return False

    def has_version(
        self,
        capability: str,
        version: str,
    ) -> bool:
        """Check whether a capability version is registered."""

        capability = capability.strip().lower()
        return any(
            record.version == version
            for record in self._versions.get(capability, [])
        )

    def clear(self) -> None:
        """Remove all tracked versions."""

        self._versions.clear()
        self._persist()


VERSION_REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "runtime" / "upgrade_versions.json"
)
version_manager = VersionManager(storage_path=VERSION_REGISTRY_PATH)
