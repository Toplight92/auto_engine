"""One-shot entry point for the systemd scheduled archive backup service."""
from __future__ import annotations

import json
import os
from pathlib import Path

from app.core.config import BASE_DIR, PROJECTS_DIR
from app.memory.project_memory import ProjectMemory
from app.memory.scheduled_archive_backup import (
    ScheduledArchiveBackup,
    SystemdServiceQuiescence,
)


def _path(name: str, default: str) -> Path:
    value = Path(os.environ.get(name, default)).expanduser()
    return value if value.is_absolute() else (BASE_DIR / value).resolve()


def main() -> int:
    service_name = os.environ.get("AUTO_ENGINE_SERVICE_NAME", "").strip()
    if not service_name:
        raise RuntimeError(
            "AUTO_ENGINE_SERVICE_NAME must identify the systemd service that runs Auto Engine."
        )
    retention_raw = os.environ.get("AUTO_ENGINE_BACKUP_RETENTION", "14")
    try:
        retention = int(retention_raw)
    except ValueError as exc:
        raise RuntimeError("AUTO_ENGINE_BACKUP_RETENTION must be an integer.") from exc
    if retention < 1 or retention > 365:
        raise RuntimeError("AUTO_ENGINE_BACKUP_RETENTION must be between 1 and 365.")

    backup = ScheduledArchiveBackup(
        ProjectMemory(Path(os.environ.get("AUTO_ENGINE_PROJECTS_DIR", str(PROJECTS_DIR)))),
        SystemdServiceQuiescence(service_name),
        _path("AUTO_ENGINE_BACKUP_ROOT", "backups/project-archives"),
        _path("AUTO_ENGINE_ARTIFACT_ROOT", "artifacts/client-deliverables"),
        keep_last=retention,
    )
    result = backup.run_once()
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
