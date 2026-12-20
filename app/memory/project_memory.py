"""Persistent project memory for Auto Engine."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from functools import wraps

from app.core.storage_write_coordination import StorageWriteCoordinator
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import PROJECTS_DIR
from app.core.models import Project, Requirement
from app.memory.project_registry import ProjectRegistry
from app.memory.project_archive_backup import ProjectArchiveBackup
from app.memory.project_versioning import ProjectVersionStore


def _writer_locked(method):
    """Serialize every public project-store mutation with backup snapshots."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.write_coordinator.writer():
            return method(self, *args, **kwargs)
    return wrapped


class ProjectMemory:
    """Store and retrieve project state and project history."""

    PROTECTED_UPDATE_FIELDS = frozenset({
        "status",
        "current_stage",
        "approvals",
        "deployment_readiness",
        "agent_outputs",
    })

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.base_dir = Path(base_dir or PROJECTS_DIR)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.write_coordinator = StorageWriteCoordinator.for_project_store(self.base_dir)
        self.registry = ProjectRegistry(self.base_dir / "project_registry.sqlite3")
        self.version_store = ProjectVersionStore(self.base_dir, self.registry)
        self.archive_backup = ProjectArchiveBackup(self.base_dir)

    def _project_dir(self, project_id: str) -> Path:
        """Return the project directory without allowing path escape."""
        if not project_id or not project_id.strip():
            raise ValueError("Project ID cannot be empty.")

        root = (self.base_dir / project_id).resolve()
        projects_root = self.base_dir.resolve()

        if root == projects_root or projects_root not in root.parents:
            raise ValueError("Invalid project path.")

        return root

    def _project_file(self, project_id: str) -> Path:
        """Return the main project-state file."""
        return self._project_dir(project_id) / "project.json"

    def _history_file(self, project_id: str) -> Path:
        """Return the project-history file."""
        return self._project_dir(project_id) / "history.json"

    @staticmethod
    def _serialize(value: Any) -> Any:
        """Convert supported Python objects into JSON-safe values."""

        if is_dataclass(value):
            return {
                key: ProjectMemory._serialize(item)
                for key, item in asdict(value).items()
            }

        if isinstance(value, dict):
            return {
                str(key): ProjectMemory._serialize(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [ProjectMemory._serialize(item) for item in value]

        if isinstance(value, datetime):
            return value.isoformat()

        if hasattr(value, "__dict__"):
            return ProjectMemory._serialize(vars(value))

        return value

    @_writer_locked
    def save_project(self, project: Project) -> Path:
        """Save the current project snapshot."""

        project_dir = self._project_dir(project.project_id)
        project_dir.mkdir(parents=True, exist_ok=True)

        allowed_statuses = {
            "active",
            "ready_for_final_review",
            "blocked_for_deployment",
            "authorized_for_deployment",
            "deployment_simulated",
            "deployed",
            "marketing_handoff_completed",
            "design_handoff_completed",
            "interior_handoff_completed",
            "awaiting_service_execution",
            "service_completed",
            "handed_over",
            "independence_verified",
        }

        if project.status not in allowed_statuses:
            raise ValueError(
                "Invalid project lifecycle status for persistence: "
                f"{project.status!r}"
            )

        project.project_code = self.registry.register_project(self._serialize(project))
        project_file = self._project_file(project.project_id)

        data = self._serialize(project)

        project_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        version_record = self.version_store.capture(data)

        self.record_event(
            project.project_id,
            event_type="project_saved",
            details={
                "stage": project.current_stage,
                "status": project.status,
                "version_number": version_record["version_number"],
                "version_id": version_record["version_id"],
                "snapshot_sha256": version_record["sha256"],
            },
        )

        return project_file

    def load_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Load a saved project snapshot."""

        project_file = self._project_file(project_id)

        if not project_file.exists():
            return None

        return json.loads(project_file.read_text(encoding="utf-8"))

    @_writer_locked
    def load_project_object(
        self,
        project_id: str,
    ) -> Optional[Project]:
        """Load a persisted project and reconstruct it as a Project object."""

        resolved_id = self.registry.resolve_project_id(project_id) or project_id
        data = self.load_project(resolved_id)

        if data is None:
            return None

        if not isinstance(data, dict):
            raise ValueError(
                "Persisted project state must be a JSON object."
            )

        persisted_project_id = data.get("project_id")
        if persisted_project_id != resolved_id:
            raise ValueError(
                "Persisted project ID does not match the requested project ID."
            )

        collection_types = {
            "requirements": list,
            "integrations": list,
            "agent_outputs": dict,
            "client_updates": list,
            "approvals": list,
            "deployment_readiness": dict,
        }

        for field, expected_type in collection_types.items():
            if field in data and not isinstance(data[field], expected_type):
                raise TypeError(
                    f"Persisted project field '{field}' must be "
                    f"{expected_type.__name__}."
                )

        persisted_status = data.get("status", "active")
        allowed_statuses = {
            "active",
            "ready_for_final_review",
            "blocked_for_deployment",
            "authorized_for_deployment",
            "deployment_simulated",
            "deployed",
            "marketing_handoff_completed",
            "design_handoff_completed",
            "interior_handoff_completed",
            "awaiting_service_execution",
            "service_completed",
            "handed_over",
            "independence_verified",
        }

        if persisted_status not in allowed_statuses:
            raise ValueError(
                "Invalid persisted project lifecycle status: "
                f"{persisted_status!r}"
            )

        requirements = []

        for item in data.get("requirements", []):
            if isinstance(item, dict):
                requirements.append(
                    Requirement(**item)
                )
            elif isinstance(item, str):
                requirements.append(
                    Requirement(
                        name=item,
                        description=item,
                        required=True,
                        confirmed=True,
                        value=item,
                    )
                )
            else:
                raise TypeError(
                    "Unsupported persisted requirement type: "
                    f"{type(item).__name__}"
                )

        integrations = data.get("integrations", [])

        if isinstance(integrations, dict):
            integrations = [integrations]

        project = Project(
            project_id=data["project_id"],
            project_code=data.get("project_code"),
            client_name=data.get("client_name"),
            title=data.get("title"),
            description=data.get("description", ""),
            project_type=data.get("project_type"),
            requirements=requirements,
            current_stage=data.get("current_stage", "intake"),
            status=persisted_status,
            architecture=data.get("architecture", {}),
            workflow=data.get("workflow", {}),
            integrations=integrations,
            agent_outputs=data.get("agent_outputs", {}),
            client_updates=data.get("client_updates", []),
            approvals=data.get("approvals", []),
            deployment_readiness=data.get("deployment_readiness", {}),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )
        # Register legacy projects on first recovery and repair a missing index
        # entry without changing their internal storage identity.
        registered_code = self.registry.register_project(self._serialize(project))
        if project.project_code != registered_code:
            project.project_code = registered_code
            project_file = self._project_file(project.project_id)
            project_file.write_text(
                json.dumps(self._serialize(project), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        return project


    @_writer_locked
    def record_event(
        self,
        project_id: str,
        event_type: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Append an event to the project's history."""

        project_dir = self._project_dir(project_id)
        project_dir.mkdir(parents=True, exist_ok=True)

        history_file = self._history_file(project_id)

        if history_file.exists():
            try:
                history = json.loads(
                    history_file.read_text(encoding="utf-8")
                )
            except json.JSONDecodeError as exc:
                raise ValueError(
                    "Project history is not valid JSON."
                ) from exc

            if not isinstance(history, list):
                raise ValueError(
                    "Project history must be a list of events."
                )

            if any(not isinstance(event, dict) for event in history):
                raise ValueError(
                    "Project history contains an invalid event entry."
                )
        else:
            history = []

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "details": self._serialize(details or {}),
        }

        history.append(event)

        history_file.write_text(
            json.dumps(history, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        return event

    def get_history(self, project_id: str) -> List[Dict[str, Any]]:
        """Return the complete project event history."""

        history_file = self._history_file(project_id)

        if not history_file.exists():
            return []

        try:
            history = json.loads(
                history_file.read_text(encoding="utf-8")
            )
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Project history is not valid JSON."
            ) from exc

        if not isinstance(history, list):
            raise ValueError(
                "Project history must be a list of events."
            )

        if any(not isinstance(event, dict) for event in history):
            raise ValueError(
                "Project history contains an invalid event entry."
            )

        return history

    @_writer_locked
    def update_project(
        self,
        project_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Update selected project fields."""

        project = self.load_project(project_id)

        if project is None:
            return None

        protected_fields = sorted(
            set(updates).intersection(self.PROTECTED_UPDATE_FIELDS)
        )
        if protected_fields:
            raise ValueError(
                "Protected project fields must be changed through "
                f"their controlled workflows: {', '.join(protected_fields)}"
            )

        for key, value in updates.items():
            if key in project:
                project[key] = self._serialize(value)

        project["updated_at"] = datetime.now(timezone.utc).isoformat()

        project["project_code"] = self.registry.register_project(project)
        project_file = self._project_file(project_id)

        project_file.write_text(
            json.dumps(project, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        version_record = self.version_store.capture(project)
        self.record_event(
            project_id,
            event_type="project_updated",
            details={
                "fields": list(updates.keys()),
                "version_number": version_record["version_number"],
                "version_id": version_record["version_id"],
                "snapshot_sha256": version_record["sha256"],
            },
        )

        return project

    def list_projects(self) -> List[str]:
        """Return IDs of projects that have stored project data."""

        if not self.base_dir.exists():
            return []

        project_ids = []

        for item in self.base_dir.iterdir():
            if item.is_dir() and (item / "project.json").exists():
                project_ids.append(item.name)

        return sorted(project_ids)



    def create_project_archive_backup(
        self,
        backup_root: Path,
        *,
        quiescence_confirmed: bool = False,
        additional_sources: Dict[str, Path] | None = None,
    ) -> Dict[str, Any]:
        """Back up project records and explicitly selected external deliverables."""
        return self.archive_backup.create_backup(
            backup_root,
            quiescence_confirmed=quiescence_confirmed,
            additional_sources=additional_sources,
        )

    def verify_project_archive_backup(self, backup_path: Path) -> Dict[str, Any]:
        """Verify a previously created project archive backup."""
        return self.archive_backup.verify_backup(backup_path)

    def restore_project_archive_backup(
        self,
        backup_path: Path,
        destination: Path,
    ) -> Dict[str, Any]:
        """Restore an archive into a separate new directory, never over live data."""
        return self.archive_backup.restore_to_new_directory(backup_path, destination)



    @_writer_locked
    def migrate_legacy_projects(
        self,
        *,
        batch_size: int = 250,
        dry_run: bool = True,
    ) -> Dict[str, Any]:
        """Backfill stored projects into the registry using bounded memory.

        Dry-run is the default. Applying the migration is idempotent: existing
        codes are preserved, missing codes are written atomically, and original
        history and artifact files are never moved or deleted.
        """
        if not 1 <= batch_size <= 1000:
            raise ValueError("Migration batch size must be between 1 and 1000.")

        result: Dict[str, Any] = {
            "dry_run": dry_run,
            "scanned": 0,
            "already_indexed": 0,
            "registered": 0,
            "codes_backfilled": 0,
            "failed": 0,
            "error_samples": [],
            "complete": False,
        }
        batch: List[Dict[str, Any]] = []

        # Reserve every pre-existing code before allocating codes for legacy
        # records that have none. Filesystem iteration order is not guaranteed.
        if not dry_run:
            imported_codes: List[str] = []

            def reserve_imported_batch() -> None:
                if imported_codes:
                    self.registry.advance_sequences_for_codes(imported_codes)
                    imported_codes.clear()

            with os.scandir(self.base_dir) as code_entries:
                for entry in code_entries:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    candidate = Path(entry.path) / "project.json"
                    if os.path.islink(candidate) or not candidate.is_file():
                        continue
                    try:
                        snapshot = json.loads(candidate.read_text(encoding="utf-8"))
                        if (
                            isinstance(snapshot, dict)
                            and str(snapshot.get("project_id") or "").strip() == entry.name
                            and snapshot.get("project_code")
                        ):
                            imported_codes.append(str(snapshot["project_code"]))
                            if len(imported_codes) >= batch_size:
                                reserve_imported_batch()
                    except (OSError, UnicodeError, json.JSONDecodeError):
                        # The main pass records malformed/unreadable snapshots.
                        continue
            reserve_imported_batch()

        def note_error(project_dir: str, exc: Exception) -> None:
            result["failed"] += 1
            if len(result["error_samples"]) < 50:
                result["error_samples"].append({
                    "project_directory": project_dir,
                    "error_type": type(exc).__name__,
                })

        def flush_batch() -> None:
            if not batch:
                return
            try:
                codes = self.registry.register_projects(batch)
                registered = list(zip(batch, codes))
            except Exception:
                # Isolate a bad legacy row rather than losing a whole batch.
                registered = []
                for item in batch:
                    try:
                        code = self.registry.register_project(item)
                        registered.append((item, code))
                    except Exception as exc:
                        note_error(str(item.get("project_id") or "unknown"), exc)

            for item, code in registered:
                project_id = str(item["project_id"])
                project_file = self._project_file(project_id)
                if not item.get("project_code"):
                    item["project_code"] = code
                    temporary_file = project_file.with_name("project.json.registry.tmp")
                    try:
                        temporary_file.write_text(
                            json.dumps(item, indent=2, ensure_ascii=False),
                            encoding="utf-8",
                        )
                        temporary_file.replace(project_file)
                        result["codes_backfilled"] += 1
                    except Exception as exc:
                        try:
                            temporary_file.unlink(missing_ok=True)
                        except OSError:
                            pass
                        note_error(project_id, exc)
                try:
                    self.version_store.capture(item, change_note="Historical project baseline")
                except Exception as exc:
                    note_error(project_id, exc)
                result["registered"] += 1
            batch.clear()

        with os.scandir(self.base_dir) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                project_file = Path(entry.path) / "project.json"
                if os.path.islink(project_file) or not project_file.is_file():
                    continue

                result["scanned"] += 1
                try:
                    data = json.loads(project_file.read_text(encoding="utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("Project snapshot must be a JSON object.")
                    project_id = str(data.get("project_id") or "").strip()
                    if not project_id or project_id != entry.name:
                        raise ValueError("Project ID does not match its storage directory.")

                    if self.registry.get_by_project_id(project_id):
                        result["already_indexed"] += 1
                    if dry_run:
                        continue
                    batch.append(data)
                    if len(batch) >= batch_size:
                        flush_batch()
                except Exception as exc:
                    note_error(entry.name, exc)

        if not dry_run:
            flush_batch()
        result["complete"] = True
        result["eligible"] = result["scanned"] - result["failed"]
        return result


    def list_project_versions(
        self,
        project_reference: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List immutable version metadata by project code or internal ID."""
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return []
        return self.version_store.list_versions(
            project_id,
            limit=limit,
            offset=offset,
        )

    def get_project_version(
        self,
        project_reference: str,
        version_number: int,
    ) -> Optional[Dict[str, Any]]:
        """Read and checksum-verify a stored project version."""
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return None
        try:
            return self.version_store.read_version(project_id, version_number)
        except FileNotFoundError:
            return None

    def search_projects(self, query: str = "", **filters: Any) -> List[Dict[str, Any]]:
        """Search indexed project identity and archive metadata."""
        return self.registry.search(query, **filters)

    def resolve_project_id(self, project_reference: str) -> Optional[str]:
        """Resolve either a permanent project code or internal project ID."""
        return self.registry.resolve_project_id(project_reference)

    def get_project_registry_record(self, project_reference: str) -> Optional[Dict[str, Any]]:
        """Return indexed metadata for a project code or internal ID."""
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return None
        return self.registry.get_by_project_id(project_id)


    def rename_project(self, project_reference: str, project_name: str) -> Optional[Dict[str, Any]]:
        """Change a project's display name without changing its permanent code."""
        name = (project_name or "").strip()
        if not name:
            raise ValueError("Project name cannot be empty.")
        if len(name) > 160:
            raise ValueError("Project name cannot exceed 160 characters.")
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return None
        return self.update_project(project_id, {"title": name})

    @_writer_locked
    def archive_project(self, project_reference: str) -> Optional[Dict[str, Any]]:
        """Mark a project archived without moving or deleting its records."""
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return None
        record = self.registry.mark_archived(project_id)
        if record:
            self.record_event(
                project_id,
                event_type="project_archived",
                details={"project_code": record["project_code"]},
            )
        return record


    def preview_project_version_restore(
        self,
        project_reference: str,
        version_number: int,
    ) -> Optional[Dict[str, Any]]:
        """Preview a historical project-record recovery without changing state."""
        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            return None
        current = self.load_project(project_id)
        historical = self.get_project_version(project_id, version_number)
        if current is None or historical is None:
            return None
        target = historical["snapshot"]
        if target.get("project_id") != project_id:
            raise ValueError("Historical project identity does not match the selected project.")
        fields = sorted(
            key for key in set(current) | set(target)
            if current.get(key) != target.get(key)
        )
        return {
            "project_id": project_id,
            "project_code": current.get("project_code"),
            "current_version": (
                self.list_project_versions(project_id, limit=1)[0]["version_number"]
                if self.list_project_versions(project_id, limit=1) else None
            ),
            "selected_version": version_number,
            "selected_version_id": historical["version"]["version_id"],
            "selected_created_at": historical["version"]["created_at"],
            "selected_stage": historical["version"]["stage"],
            "selected_lifecycle_status": historical["version"]["lifecycle_status"],
            "changed_fields": fields,
            "redacted_fields": list(historical["version"].get("redacted_fields", [])),
            "requires_explicit_approval": True,
            "production_rollback_included": False,
        }

    @_writer_locked
    def restore_project_version(
        self,
        project_reference: str,
        version_number: int,
        *,
        confirmed_project_code: str,
        approved_by: str,
        approval_reference: str,
    ) -> Dict[str, Any]:
        """Restore an engineering record as a new version after explicit approval.

        This never rolls back a client's deployed product or deletes history.
        Credential values redacted in the historical snapshot are retained from
        the current record when available and otherwise omitted for re-entry.
        """
        from copy import deepcopy

        project_id = self.resolve_project_id(project_reference)
        if project_id is None:
            raise FileNotFoundError("Project was not found.")
        current = self.load_project(project_id)
        if current is None:
            raise FileNotFoundError("Project record is unavailable.")
        permanent_code = str(current.get("project_code") or "")
        if not permanent_code or confirmed_project_code.strip().upper() != permanent_code.upper():
            raise ValueError("Confirmed project code does not match the selected project.")
        if not approved_by.strip() or not approval_reference.strip():
            raise ValueError("Named approval and an approval reference are required.")

        historical = self.get_project_version(project_id, version_number)
        if historical is None:
            raise FileNotFoundError(f"Project version {version_number} was not found.")
        restored = deepcopy(historical["snapshot"])
        if restored.get("project_id") != project_id:
            raise ValueError("Historical project identity does not match the selected project.")

        # Never roll back current lifecycle controls or project ownership identity.
        for field in ("project_code", "status", "current_stage", "approvals", "deployment_readiness"):
            if field in current:
                restored[field] = deepcopy(current[field])
            else:
                restored.pop(field, None)

        # A historical redaction marker is not a credential. Preserve a current
        # value at the same path, or remove the field so it can be re-entered.
        import re
        for path in historical["version"].get("redacted_fields", []):
            parts = [int(part) if part.isdigit() else part for part in path.replace("[", ".").replace("]", "").split(".") if part]
            source = current
            target = restored
            for part in parts[:-1]:
                if isinstance(source, dict) and isinstance(part, str):
                    source = source.get(part)
                elif isinstance(source, list) and isinstance(part, int) and part < len(source):
                    source = source[part]
                else:
                    source = None
                if isinstance(target, dict) and isinstance(part, str):
                    target = target.get(part)
                elif isinstance(target, list) and isinstance(part, int) and part < len(target):
                    target = target[part]
                else:
                    target = None
            if not parts:
                continue
            last = parts[-1]
            if isinstance(target, dict) and isinstance(last, str):
                if isinstance(source, dict) and last in source:
                    target[last] = deepcopy(source[last])
                else:
                    target.pop(last, None)
            elif isinstance(target, list) and isinstance(last, int) and last < len(target):
                if isinstance(source, list) and last < len(source):
                    target[last] = deepcopy(source[last])
                else:
                    target[last] = None

        restored["updated_at"] = datetime.now(timezone.utc).isoformat()
        project_file = self._project_file(project_id)
        original_bytes = project_file.read_bytes()
        temporary_file = project_file.with_name(f".{project_file.name}.recovery.tmp")
        try:
            temporary_file.write_text(
                json.dumps(restored, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            try:
                os.chmod(temporary_file, 0o600)
            except OSError:
                pass
            temporary_file.replace(project_file)
            version_record = self.version_store.capture(
                restored,
                change_note=(
                    f"Approved recovery from version {version_number} "
                    f"({historical['version']['version_id']})"
                ),
            )
        except Exception:
            temporary_file.unlink(missing_ok=True)
            rollback_file = project_file.with_name(f".{project_file.name}.recovery-rollback.tmp")
            rollback_file.write_bytes(original_bytes)
            rollback_file.replace(project_file)
            raise

        self.record_event(
            project_id,
            event_type="project_version_restored",
            details={
                "project_code": permanent_code,
                "source_version_number": version_number,
                "source_version_id": historical["version"]["version_id"],
                "recovery_version_number": version_record["version_number"],
                "recovery_version_id": version_record["version_id"],
                "approved_by": approved_by.strip(),
                "approval_reference": approval_reference.strip(),
                "redacted_credentials_requiring_reentry": [
                    path for path in historical["version"].get("redacted_fields", [])
                    if not self._path_exists(restored, path)
                ],
                "production_rollback_performed": False,
            },
        )
        return {
            "project_id": project_id,
            "project_code": permanent_code,
            "source_version_number": version_number,
            "recovery_version": version_record,
            "status": "PROJECT_RECORD_RESTORED",
            "production_rollback_performed": False,
        }

    @staticmethod
    def _path_exists(value: Any, path: str) -> bool:
        import re
        parts = [int(part) if part.isdigit() else part for part in path.replace("[", ".").replace("]", "").split(".") if part]
        current = value
        for part in parts:
            if isinstance(current, dict) and isinstance(part, str) and part in current:
                current = current[part]
            elif isinstance(current, list) and isinstance(part, int) and part < len(current):
                current = current[part]
            else:
                return False
        return True

project_memory = ProjectMemory()
