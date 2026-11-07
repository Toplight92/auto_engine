"""Version and upgrade tracking for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Dict, List, Optional


@dataclass
class CapabilityVersion:
    """Track one capability version."""

    capability: str
    version: str
    status: str = "proposed"
    source: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )


class VersionManager:
    """Track capability versions and upgrade states."""

    name = "version_manager"

    def __init__(self) -> None:
        self._versions: Dict[str, List[CapabilityVersion]] = {}

    def register(
        self,
        capability: str,
        version: str,
        *,
        status: str = "proposed",
        source: Optional[str] = None,
        notes: Optional[List[str]] = None,
    ) -> CapabilityVersion:
        """Register a new capability version."""

        capability = capability.strip().lower()
        version = version.strip()

        if not capability:
            raise ValueError("Capability cannot be empty.")

        if not version:
            raise ValueError("Version cannot be empty.")

        record = CapabilityVersion(
            capability=capability,
            version=version,
            status=status,
            source=source,
            notes=list(notes or []),
        )

        self._versions.setdefault(capability, []).append(record)

        return record

    def get_current(
        self,
        capability: str,
    ) -> Optional[CapabilityVersion]:
        """Return the most recently registered version."""

        capability = capability.strip().lower()

        versions = self._versions.get(capability, [])

        if not versions:
            return None

        return versions[-1]

    def list_versions(
        self,
        capability: Optional[str] = None,
    ) -> List[CapabilityVersion]:
        """Return tracked versions."""

        if capability is not None:
            return list(
                self._versions.get(
                    capability.strip().lower(),
                    [],
                )
            )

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


version_manager = VersionManager()
