"""Opt-in scheduled project archive backups, retention, and isolated recovery drills.

This service never assumes that a running process is quiescent. The runtime must
inject callbacks that pause and resume *all* project/archive and client-deliverables writers. Without a
successful pause acknowledgement, a backup is skipped. The service is opt-in:
the application lifecycle must explicitly start it after configuring those
callbacks.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from app.memory.project_archive_backup import ProjectArchiveBackup
from app.memory.project_memory import ProjectMemory


_BACKUP_NAME = re.compile(r"^project-archive-\d{8}T\d{6}Z-[a-f0-9]{10}$")


@dataclass(frozen=True)
class BackupAutomationConfig:
    """Runtime policy for scheduled backups and recovery drills."""

    projects_dir: Path
    backup_root: Path
    deliverables_dir: Path
    interval_seconds: int = 24 * 60 * 60
    retain_last: int = 14
    retain_days: int = 90
    drill_every_n_backups: int = 7
    drill_root: Optional[Path] = None

    def __post_init__(self) -> None:
        if self.interval_seconds < 60:
            raise ValueError("Backup interval must be at least 60 seconds.")
        if self.retain_last < 1:
            raise ValueError("Retention must keep at least one backup.")
        if self.retain_days < 1:
            raise ValueError("Retention age must be at least one day.")
        if self.drill_every_n_backups < 1:
            raise ValueError("Recovery drill interval must be at least one backup.")
        projects = Path(self.projects_dir).expanduser().resolve()
        backup = Path(self.backup_root).expanduser().resolve()
        deliverables = Path(self.deliverables_dir).expanduser().resolve()
        drill = Path(self.drill_root or (backup / "recovery-drills")).expanduser().resolve()
        if backup == projects or backup in projects.parents or projects in backup.parents:
            raise ValueError("Backup storage must be separate from the live project archive.")
        if backup == deliverables or backup in deliverables.parents or deliverables in backup.parents:
            raise ValueError("Backup storage must be separate from client deliverables.")
        if drill == projects or drill in projects.parents or projects in drill.parents:
            raise ValueError("Recovery drill storage must be separate from live projects.")
        if drill == backup or drill in backup.parents:
            raise ValueError("Recovery drill storage must not be inside the backup set.")
        if drill == deliverables or drill in deliverables.parents or deliverables in drill.parents:
            raise ValueError("Recovery drill storage must be separate from client deliverables.")
        object.__setattr__(self, "projects_dir", projects)
        object.__setattr__(self, "backup_root", backup)
        object.__setattr__(self, "deliverables_dir", deliverables)
        object.__setattr__(self, "drill_root", drill)


class BackupAutomationService:
    """Background scheduler with explicit writer-quiescence and recovery checks.

    pause_writers must stop new writes and wait for in-flight writes to finish,
    returning True only when both the project archive and client deliverables are quiescent. resume_writers
    must always restore normal operation. These callbacks are deployment/runtime
    responsibilities; this class does not pretend a thread lock can stop other
    processes or workers.
    """

    def __init__(
        self,
        config: BackupAutomationConfig,
        *,
        pause_writers: Callable[[], bool],
        resume_writers: Callable[[], None],
    ) -> None:
        if not callable(pause_writers) or not callable(resume_writers):
            raise TypeError("Backup automation requires writer pause and resume callbacks.")
        self.config = config
        self.pause_writers = pause_writers
        self.resume_writers = resume_writers
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._cycle_lock = threading.Lock()
        self._status_lock = threading.Lock()
        self._status: Dict[str, Any] = {
            "state": "STOPPED",
            "last_backup": None,
            "last_drill": None,
            "last_error": None,
            "backups_created": 0,
            "drills_completed": 0,
        }

    def status(self) -> Dict[str, Any]:
        with self._status_lock:
            return dict(self._status)

    def start(self, *, run_immediately: bool = True) -> None:
        """Start one scheduler thread; repeated starts are idempotent."""
        with self._status_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._status["state"] = "RUNNING"
            self._thread = threading.Thread(
                target=self._run,
                args=(run_immediately,),
                name="auto-engine-backup-scheduler",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: Optional[float] = 30.0) -> bool:
        """Request graceful stop and wait for the current operation to finish."""
        self._stop_event.set()
        thread = self._thread
        if thread is None:
            with self._status_lock:
                self._status["state"] = "STOPPED"
            return True
        thread.join(timeout=timeout)
        stopped = not thread.is_alive()
        if stopped:
            with self._status_lock:
                self._status["state"] = "STOPPED"
        return stopped

    def run_once(self) -> Dict[str, Any]:
        """Create and verify one backup, apply retention, and run due drills."""
        if not self._cycle_lock.acquire(blocking=False):
            return {"status": "SKIPPED", "reason": "A backup cycle is already running."}
        paused = False
        try:
            if self.pause_writers() is not True:
                result = {
                    "status": "SKIPPED",
                    "reason": "Runtime did not confirm that all project/archive and client-deliverables writers were paused.",
                }
                self._record_error(result["reason"])
                return result
            paused = True
            backup_api = ProjectArchiveBackup(self.config.projects_dir)
            created = backup_api.create_backup(
                self.config.backup_root,
                quiescence_confirmed=True,
                additional_sources={"client_deliverables": self.config.deliverables_dir},
            )
            verified = backup_api.verify_backup(Path(created["backup_path"]))
            if verified.get("status") != "BACKUP_VERIFIED":
                raise RuntimeError("New archive backup did not pass verification.")
            with self._status_lock:
                self._status["backups_created"] += 1
                count = self._status["backups_created"]
                self._status["last_backup"] = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "path": created["backup_path"],
                    "project_count": verified["project_count"],
                    "file_count": verified["file_count"],
                }
                self._status["last_error"] = None

            retention = self.apply_retention()
            drill = None
            if count % self.config.drill_every_n_backups == 0:
                drill = self.run_recovery_drill(Path(created["backup_path"]))
            return {
                "status": "BACKUP_CYCLE_COMPLETED",
                "backup": created,
                "verification": verified,
                "retention": retention,
                "recovery_drill": drill,
            }
        except Exception as exc:
            self._record_error(f"{type(exc).__name__}: {exc}")
            raise
        finally:
            resume_error = None
            if paused:
                try:
                    self.resume_writers()
                except Exception as exc:
                    resume_error = exc
                    self._record_error(
                        f"CRITICAL: writer resume failed: {type(exc).__name__}: {exc}"
                    )
            self._cycle_lock.release()
            if resume_error is not None:
                raise RuntimeError(
                    "CRITICAL: backup cycle could not resume project writers."
                ) from resume_error

    def apply_retention(self) -> Dict[str, Any]:
        """Prune only recognized, verified backups while keeping recent copies."""
        root = self.config.backup_root
        if not root.exists():
            return {"deleted": [], "kept": []}
        api = ProjectArchiveBackup(self.config.projects_dir)
        candidates = []
        for entry in root.iterdir():
            if not entry.is_dir() or entry.is_symlink() or not _BACKUP_NAME.fullmatch(entry.name):
                continue
            try:
                verified = api.verify_backup(entry)
                created = datetime.fromisoformat(
                    json.loads((entry / "manifest.json").read_text(encoding="utf-8"))["created_at"]
                )
                if created.tzinfo is None:
                    continue
                candidates.append((created.astimezone(timezone.utc), entry, verified))
            except Exception:
                # An unverified backup is never auto-deleted.
                continue
        candidates.sort(key=lambda item: item[0], reverse=True)
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.config.retain_days)
        keep_paths = {item[1] for item in candidates[: self.config.retain_last]}
        deleted = []
        kept = []
        for created, path, _ in candidates:
            if path in keep_paths or created >= cutoff:
                kept.append(str(path))
                continue
            shutil.rmtree(path)
            deleted.append(str(path))
        return {"deleted": deleted, "kept": kept}

    def run_recovery_drill(self, backup_path: Path) -> Dict[str, Any]:
        """Restore a backup into an isolated temporary tree and inspect its contents."""
        api = ProjectArchiveBackup(self.config.projects_dir)
        verified = api.verify_backup(backup_path)
        drill_parent = Path(self.config.drill_root)
        drill_parent.mkdir(parents=True, exist_ok=True)
        destination = drill_parent / f"drill-{uuid.uuid4().hex}"
        started = datetime.now(timezone.utc).isoformat()
        try:
            restored = api.restore_to_new_directory(backup_path, destination)
            recovered_memory = ProjectMemory(destination)
            project_ids = recovered_memory.list_projects()
            if len(project_ids) != verified["project_count"]:
                raise RuntimeError("Recovery drill project count differs from the verified backup.")
            for project_id in project_ids:
                record = recovered_memory.load_project(project_id)
                if not isinstance(record, dict) or record.get("project_id") != project_id:
                    raise RuntimeError(f"Recovered project record is invalid: {project_id}")
            external = {
                item["name"]: item for item in verified.get("external_sources", [])
            }
            deliverables = external.get("client_deliverables")
            deliverable_root = destination / "external" / "client_deliverables"
            deliverable_count = 0
            if deliverables and deliverables.get("available"):
                if not deliverable_root.is_dir():
                    raise RuntimeError("Recovered client deliverables directory is missing.")
                deliverable_count = sum(1 for path in deliverable_root.rglob("*") if path.is_file())
                if deliverable_count != deliverables["file_count"]:
                    raise RuntimeError("Recovered client deliverables count does not match the backup.")
            report = {
                "status": "RECOVERY_DRILL_PASSED",
                "started_at": started,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "backup_path": str(Path(backup_path).resolve()),
                "project_count": len(project_ids),
                "deliverable_file_count": deliverable_count,
                "restored_archive_verified": True,
                "live_archive_modified": False,
                "live_deliverables_modified": False,
            }
            self._persist_drill_report(report)
            with self._status_lock:
                self._status["drills_completed"] += 1
                self._status["last_drill"] = report
            return report
        except Exception as exc:
            report = {
                "status": "RECOVERY_DRILL_FAILED",
                "started_at": started,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "backup_path": str(Path(backup_path).resolve()),
                "error": f"{type(exc).__name__}: {exc}",
                "live_archive_modified": False,
                "live_deliverables_modified": False,
            }
            self._persist_drill_report(report)
            with self._status_lock:
                self._status["last_drill"] = report
            raise
        finally:
            if destination.exists():
                shutil.rmtree(destination, ignore_errors=True)

    def _persist_drill_report(self, report: Dict[str, Any]) -> None:
        """Persist a recovery drill audit report outside its temporary restore."""
        report_dir = Path(self.config.drill_root) / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        report_path = report_dir / f"recovery-drill-{stamp}-{uuid.uuid4().hex[:8]}.json"
        temporary = report_path.with_name(report_path.name + ".tmp")
        temporary.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(report_path)

    def _record_error(self, message: str) -> None:
        with self._status_lock:
            self._status["last_error"] = message

    def _run(self, run_immediately: bool) -> None:
        if run_immediately and not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception:
                pass
        while not self._stop_event.wait(self.config.interval_seconds):
            try:
                self.run_once()
            except Exception:
                # Preserve the failure in status; retry on the next interval.
                continue
        with self._status_lock:
            self._status["state"] = "STOPPED"


def backup_automation_from_environment(
    *,
    projects_dir: Path,
    pause_writers: Callable[[], bool],
    resume_writers: Callable[[], None],
) -> BackupAutomationService:
    """Build an opt-in scheduler from environment configuration.

    AUTO_ENGINE_BACKUP_ENABLED defaults to false. The runtime must explicitly
    call start() after supplying a real writer-quiescence adapter.
    """
    if os.getenv("AUTO_ENGINE_BACKUP_ENABLED", "false").lower() != "true":
        raise RuntimeError("Scheduled backups are disabled; set AUTO_ENGINE_BACKUP_ENABLED=true.")
    base = Path(__file__).resolve().parents[2]
    backup_root = Path(os.getenv("AUTO_ENGINE_BACKUP_ROOT", "backups/project-archives"))
    deliverables = Path(os.getenv("AUTO_ENGINE_ARTIFACT_ROOT", "artifacts/client-deliverables"))
    if not backup_root.is_absolute():
        backup_root = base / backup_root
    if not deliverables.is_absolute():
        deliverables = base / deliverables
    config = BackupAutomationConfig(
        projects_dir=projects_dir,
        backup_root=backup_root,
        deliverables_dir=deliverables,
        interval_seconds=int(os.getenv("AUTO_ENGINE_BACKUP_INTERVAL_SECONDS", str(24 * 60 * 60))),
        retain_last=int(os.getenv("AUTO_ENGINE_BACKUP_RETAIN_LAST", "14")),
        retain_days=int(os.getenv("AUTO_ENGINE_BACKUP_RETAIN_DAYS", "90")),
        drill_every_n_backups=int(os.getenv("AUTO_ENGINE_BACKUP_DRILL_EVERY", "7")),
    )
    return BackupAutomationService(
        config,
        pause_writers=pause_writers,
        resume_writers=resume_writers,
    )
