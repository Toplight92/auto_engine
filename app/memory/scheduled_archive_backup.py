"""Scheduled, fail-closed project archive backups with verified retention.

The scheduler never assumes that the application is idle. A quiescence
controller must pause the configured runtime and explicitly confirm that it
is stopped before a backup can begin.
"""
from __future__ import annotations

import json
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Protocol


class QuiescenceController(Protocol):
    def pause_writers(self) -> Any:
        """Return a context manager yielding True only while writers are paused."""


class SystemdServiceQuiescence:
    """Pause and later resume one systemd-managed Auto Engine service."""

    def __init__(self, service_name: str, systemctl: str = "/usr/bin/systemctl") -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.@:-]+", service_name):
            raise ValueError("Invalid systemd service name.")
        self.service_name = service_name
        self.systemctl = systemctl

    def _active_state(self) -> str:
        result = subprocess.run(
            [self.systemctl, "show", "--property=ActiveState", "--value", self.service_name],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Could not inspect Auto Engine service state: {result.stderr.strip()}"
            )
        state = result.stdout.strip()
        if state not in {"active", "inactive", "failed", "activating", "deactivating"}:
            raise RuntimeError(f"Unrecognized systemd service state: {state!r}")
        return state

    def _run(self, action: str) -> None:
        result = subprocess.run(
            [self.systemctl, action, self.service_name],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Could not {action} Auto Engine service: {result.stderr.strip()}"
            )

    @contextmanager
    def pause_writers(self) -> Iterator[bool]:
        initial_state = self._active_state()
        was_active = initial_state == "active"
        if initial_state in {"activating", "deactivating"}:
            raise RuntimeError(
                f"Auto Engine service is transitioning ({initial_state}); backup deferred."
            )
        stopped_by_us = False
        if was_active:
            self._run("stop")
            stopped_by_us = True
            if self._active_state() not in {"inactive", "failed"}:
                raise RuntimeError("Auto Engine did not stop; backup refused.")
        try:
            yield True
        finally:
            if stopped_by_us:
                self._run("start")
                if self._active_state() != "active":
                    raise RuntimeError("Auto Engine backup completed, but service restart failed.")


class ScheduledArchiveBackup:
    """Create a verified backup and prune only older, verified backups."""

    def __init__(
        self,
        memory: Any,
        quiescence: QuiescenceController,
        backup_root: Path,
        deliverables_root: Path,
        *,
        keep_last: int = 14,
    ) -> None:
        if isinstance(keep_last, bool) or keep_last < 1:
            raise ValueError("Backup retention must keep at least one backup.")
        self.memory = memory
        self.quiescence = quiescence
        self.backup_root = Path(backup_root).expanduser().resolve()
        self.deliverables_root = Path(deliverables_root).expanduser().resolve()
        self.keep_last = keep_last

    def run_once(self) -> dict[str, Any]:
        """Pause the runtime, back up, verify, resume, then apply retention."""
        with self.quiescence.pause_writers() as paused:
            if paused is not True:
                raise RuntimeError("Backup refused: writer quiescence was not confirmed.")
            created = self.memory.create_project_archive_backup(
                self.backup_root,
                quiescence_confirmed=True,
                additional_sources={"client_deliverables": self.deliverables_root},
            )
            verified = self.memory.verify_project_archive_backup(created["backup_path"])

        if verified.get("status") != "BACKUP_VERIFIED" or verified.get("valid") is not True:
            raise RuntimeError("New archive backup did not pass verification; retention was not applied.")

        pruned = self.apply_retention()
        return {
            "status": "SCHEDULED_BACKUP_VERIFIED",
            "backup": created,
            "verification": verified,
            "retention": pruned,
        }

    def apply_retention(self) -> dict[str, Any]:
        """Keep the newest verified backups; never auto-delete unverified folders."""
        if not self.backup_root.exists():
            return {"kept": 0, "deleted": [], "unverified_preserved": []}
        if self.backup_root.is_symlink() or not self.backup_root.is_dir():
            raise ValueError("Backup root is not a safe directory.")

        verified: list[tuple[str, Path]] = []
        unverified: list[str] = []
        for candidate in self.backup_root.iterdir():
            if not candidate.name.startswith("project-archive-"):
                continue
            if candidate.is_symlink() or not candidate.is_dir():
                unverified.append(candidate.name)
                continue
            try:
                result = self.memory.verify_project_archive_backup(candidate)
                if result.get("status") != "BACKUP_VERIFIED" or result.get("valid") is not True:
                    raise ValueError("Backup verification did not pass.")
                manifest = json.loads((candidate / "manifest.json").read_text(encoding="utf-8"))
                created_at = manifest.get("created_at")
                if not isinstance(created_at, str):
                    raise ValueError("Backup timestamp is missing.")
                verified.append((created_at, candidate))
            except Exception:
                unverified.append(candidate.name)

        verified.sort(key=lambda item: (item[0], item[1].name), reverse=True)
        kept = verified[: self.keep_last]
        removed = verified[self.keep_last :]
        import shutil

        deleted: list[str] = []
        for _created_at, candidate in removed:
            # Re-verify immediately before deletion to avoid deleting a changed archive.
            self.memory.verify_project_archive_backup(candidate)
            shutil.rmtree(candidate)
            deleted.append(candidate.name)

        return {
            "kept": len(kept),
            "deleted": deleted,
            "unverified_preserved": sorted(unverified),
        }
