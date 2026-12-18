"""Verified backup and isolated restore for the project archive.

Backups contain the SQLite project registry plus every regular file beneath
each registered project directory. Create backups while project writes are
quiesced; restoration always targets a new, empty directory and never replaces
the live project store.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List


_FORMAT = "auto-engine-project-archive"
_FORMAT_VERSION = 1
_REGISTRY_NAME = "project_registry.sqlite3"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(value: str) -> Path:
    posix = PurePosixPath(value)
    if posix.is_absolute() or not posix.parts or any(part in {"", ".", ".."} for part in posix.parts):
        raise ValueError("Archive contains an unsafe file path.")
    return Path(*posix.parts)


class ProjectArchiveBackup:
    """Create, verify, and restore portable project archive backups."""

    def __init__(self, projects_dir: Path) -> None:
        self.projects_dir = Path(projects_dir).resolve()

    def create_backup(
        self,
        backup_root: Path,
        *,
        quiescence_confirmed: bool = False,
        additional_sources: Dict[str, Path] | None = None,
    ) -> Dict[str, Any]:
        """Create a consistent backup after the caller has stopped project writes."""
        if quiescence_confirmed is not True:
            raise ValueError(
                "Confirm that project writes are quiesced before creating an archive backup."
            )
        backup_root = Path(backup_root).resolve()
        if backup_root == self.projects_dir or self.projects_dir in backup_root.parents:
            raise ValueError("Backup destination must be outside the live projects directory.")
        backup_root.mkdir(parents=True, exist_ok=True)
        if not self.projects_dir.is_dir():
            raise FileNotFoundError("Project archive directory does not exist.")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        archive_name = f"project-archive-{stamp}-{uuid.uuid4().hex[:10]}"
        temporary = backup_root / f".{archive_name}.building"
        destination = backup_root / archive_name
        temporary.mkdir(mode=0o700)
        try:
            files: Dict[str, Dict[str, Any]] = {}
            registry_source = self.projects_dir / _REGISTRY_NAME
            if registry_source.is_symlink() or not registry_source.is_file():
                raise FileNotFoundError("Project registry database is missing or unsafe.")

            registry_target = temporary / _REGISTRY_NAME
            self._sqlite_backup(registry_source, registry_target)
            self._add_file_record(registry_target, temporary, files)

            project_records: List[Dict[str, str]] = []
            for entry in sorted(os.scandir(self.projects_dir), key=lambda item: item.name):
                if not entry.is_dir(follow_symlinks=False):
                    continue
                project_dir = Path(entry.path)
                project_file = project_dir / "project.json"
                if project_file.is_symlink() or not project_file.is_file():
                    continue
                snapshot = json.loads(project_file.read_text(encoding="utf-8"))
                if not isinstance(snapshot, dict) or snapshot.get("project_id") != entry.name:
                    raise ValueError(f"Project identity mismatch in archive folder: {entry.name}")
                project_records.append({
                    "project_id": entry.name,
                    "project_code": str(snapshot.get("project_code") or ""),
                })
                self._copy_project_tree(project_dir, temporary / entry.name, temporary, files)

            external_sources: List[Dict[str, Any]] = []
            for source_name, source_value in sorted((additional_sources or {}).items()):
                if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", source_name):
                    raise ValueError(f"Invalid external archive source name: {source_name}")
                source_input = Path(source_value).expanduser()
                if source_input.is_symlink():
                    raise ValueError(f"External archive source cannot be a symlink: {source_input}")
                source = source_input.resolve()
                if source == self.projects_dir or self.projects_dir in source.parents or source in self.projects_dir.parents:
                    raise ValueError("External archive sources must not overlap the live project archive.")
                if source == backup_root or backup_root in source.parents or source in backup_root.parents:
                    raise ValueError("External archive sources and backup destination must not overlap.")
                archive_prefix = f"external/{source_name}"
                if not source.exists():
                    external_sources.append({
                        "name": source_name,
                        "source_directory_name": source.name,
                        "archive_prefix": archive_prefix,
                        "available": False,
                        "file_count": 0,
                    })
                    continue
                if not source.is_dir():
                    raise ValueError(f"External archive source is not a directory: {source}")
                before_count = len(files)
                self._copy_project_tree(source, temporary / archive_prefix, temporary, files)
                external_sources.append({
                    "name": source_name,
                    "source_directory_name": source.name,
                    "archive_prefix": archive_prefix,
                    "available": True,
                    "file_count": len(files) - before_count,
                })

            metadata = {
                "format": _FORMAT,
                "format_version": _FORMAT_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source_directory_name": self.projects_dir.name,
                "project_count": len(project_records),
                "projects": project_records,
                "external_sources": external_sources,
                "files": files,
            }
            metadata_file = temporary / "manifest.json"
            metadata_file.write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False, sort_keys=True),
                encoding="utf-8",
            )
            try:
                os.chmod(metadata_file, 0o600)
            except OSError:
                pass
            self._validate_archive(temporary)
            temporary.replace(destination)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise

        return {
            "status": "BACKUP_CREATED",
            "backup_path": str(destination),
            "project_count": len(project_records),
            "file_count": len(files),
            "external_sources": external_sources,
            "manifest_sha256": _sha256(destination / "manifest.json"),
            "quiescence_confirmed": True,
        }

    @staticmethod
    def _sqlite_backup(source: Path, target: Path) -> None:
        source_db = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
        target_db = sqlite3.connect(target)
        try:
            source_db.backup(target_db)
            result = target_db.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise ValueError("Backed-up project registry failed SQLite integrity_check.")
        finally:
            target_db.close()
            source_db.close()
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    @staticmethod
    def _add_file_record(
        file_path: Path,
        archive_root: Path,
        records: Dict[str, Dict[str, Any]],
    ) -> None:
        relative = file_path.relative_to(archive_root).as_posix()
        records[relative] = {"size": file_path.stat().st_size, "sha256": _sha256(file_path)}

    def _copy_project_tree(
        self,
        source: Path,
        target: Path,
        archive_root: Path,
        records: Dict[str, Dict[str, Any]],
    ) -> None:
        target.mkdir(mode=0o700, parents=True)
        with os.scandir(source) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                source_path = Path(entry.path)
                target_path = target / entry.name
                if entry.is_symlink():
                    raise ValueError(f"Symlink found in project archive: {source_path}")
                if entry.is_dir(follow_symlinks=False):
                    self._copy_project_tree(source_path, target_path, archive_root, records)
                elif entry.is_file(follow_symlinks=False):
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source_path, target_path)
                    try:
                        os.chmod(target_path, 0o600)
                    except OSError:
                        pass
                    self._add_file_record(target_path, archive_root, records)
                else:
                    raise ValueError(f"Unsupported filesystem entry in project archive: {source_path}")

    @classmethod
    def _validate_archive(cls, archive_path: Path) -> Dict[str, Any]:
        archive_path = Path(archive_path).resolve()
        manifest_path = archive_path / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("Archive manifest is missing or unsafe.")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("format") != _FORMAT
            or manifest.get("format_version") != _FORMAT_VERSION
        ):
            raise ValueError("Unsupported project archive format.")

        files = manifest.get("files")
        projects = manifest.get("projects")
        external_sources = manifest.get("external_sources", [])
        if (
            not isinstance(files, dict)
            or not isinstance(projects, list)
            or not isinstance(external_sources, list)
        ):
            raise ValueError("Archive manifest file, project, or external-source catalog is invalid.")

        seen_external_names = set()
        for source in external_sources:
            if not isinstance(source, dict):
                raise ValueError("Archive external-source metadata is invalid.")
            name = source.get("name")
            prefix = source.get("archive_prefix")
            if (
                not isinstance(name, str)
                or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", name)
                or name in seen_external_names
                or prefix != f"external/{name}"
                or not isinstance(source.get("available"), bool)
                or not isinstance(source.get("file_count"), int)
                or source["file_count"] < 0
            ):
                raise ValueError("Archive external-source metadata is invalid.")
            seen_external_names.add(name)
            actual_count = sum(
                1 for file_name in files
                if file_name.startswith(prefix + "/")
            )
            if actual_count != source["file_count"]:
                raise ValueError(f"Archive external-source file count mismatch: {name}")
            if not source["available"] and actual_count:
                raise ValueError(f"Unavailable external source contains files: {name}")

        for relative_name, expected in files.items():
            relative = _safe_relative(relative_name)
            file_path = archive_path / relative
            cursor = archive_path
            for part in relative.parts:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise ValueError(f"Archive path contains a symlink: {relative_name}")
            resolved_file = file_path.resolve()
            if archive_path not in resolved_file.parents or not resolved_file.is_file():
                raise ValueError(f"Archive file is missing or unsafe: {relative_name}")
            file_path = resolved_file
            if not isinstance(expected, dict):
                raise ValueError(f"Invalid file metadata: {relative_name}")
            if file_path.stat().st_size != expected.get("size"):
                raise ValueError(f"Archive file size mismatch: {relative_name}")
            if _sha256(file_path) != expected.get("sha256"):
                raise ValueError(f"Archive file checksum mismatch: {relative_name}")

        registry_path = archive_path / _REGISTRY_NAME
        if _REGISTRY_NAME not in files:
            raise ValueError("Archive does not contain the project registry.")
        db = sqlite3.connect(f"file:{registry_path}?mode=ro", uri=True)
        try:
            check = db.execute("PRAGMA integrity_check").fetchone()
            if not check or check[0] != "ok":
                raise ValueError("Archived project registry failed SQLite integrity_check.")
            rows = db.execute(
                "SELECT project_id, project_code FROM projects ORDER BY project_id"
            ).fetchall()
            version_rows = db.execute(
                "SELECT project_id, snapshot_path, sha256 FROM project_versions"
            ).fetchall()
        finally:
            db.close()

        catalog = {str(item.get("project_id")): str(item.get("project_code") or "") for item in projects if isinstance(item, dict)}
        if len(catalog) != len(projects) or len(catalog) != int(manifest.get("project_count", -1)):
            raise ValueError("Archive project catalog count or identity is invalid.")
        registry_catalog = {str(row[0]): str(row[1]) for row in rows}
        if catalog != registry_catalog:
            raise ValueError("Project registry and project folder catalog do not match.")

        for project_id, snapshot_path, checksum in version_rows:
            relative = _safe_relative(str(snapshot_path))
            if len(relative.parts) != 3 or relative.parts[0] != project_id or relative.parts[1] != "versions":
                raise ValueError("Archived project version references an unsafe path.")
            expected = files.get(relative.as_posix())
            if not expected or expected.get("sha256") != checksum:
                raise ValueError("Archived project version index references a missing or mismatched snapshot.")

        for project_id, _code in catalog.items():
            project_file = archive_path / _safe_relative(f"{project_id}/project.json")
            if project_file.is_symlink() or not project_file.is_file():
                raise ValueError(f"Project record is missing: {project_id}")
            record = json.loads(project_file.read_text(encoding="utf-8"))
            if not isinstance(record, dict) or record.get("project_id") != project_id:
                raise ValueError(f"Archived project identity mismatch: {project_id}")

        return {
            "valid": True,
            "project_count": len(catalog),
            "file_count": len(files),
            "external_sources": external_sources,
            "manifest_sha256": _sha256(manifest_path),
        }

    def verify_backup(self, backup_path: Path) -> Dict[str, Any]:
        """Verify manifest, every file checksum, registry integrity, and references."""
        result = self._validate_archive(Path(backup_path))
        return {"status": "BACKUP_VERIFIED", **result}

    def restore_to_new_directory(
        self,
        backup_path: Path,
        destination: Path,
    ) -> Dict[str, Any]:
        """Restore to a new empty directory; never overwrite a live archive."""
        backup_path = Path(backup_path).resolve()
        destination = Path(destination).resolve()
        if (
            destination == self.projects_dir
            or self.projects_dir in destination.parents
            or destination in self.projects_dir.parents
        ):
            raise ValueError("Recovery destination cannot overlap the current live project archive.")
        if (
            destination == backup_path
            or backup_path in destination.parents
            or destination in backup_path.parents
        ):
            raise ValueError("Recovery destination cannot overlap the source backup.")
        if destination.exists():
            if not destination.is_dir() or any(destination.iterdir()):
                raise FileExistsError("Recovery destination must not exist or must be empty.")
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)

        verification = self._validate_archive(backup_path)
        staging = destination.parent / f".{destination.name}.restore-{uuid.uuid4().hex}"
        staging.mkdir(mode=0o700)
        try:
            manifest = json.loads((backup_path / "manifest.json").read_text(encoding="utf-8"))
            for relative_name in manifest["files"]:
                relative = _safe_relative(relative_name)
                source = backup_path / relative
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                try:
                    os.chmod(target, 0o600)
                except OSError:
                    pass
            shutil.copyfile(backup_path / "manifest.json", staging / "manifest.json")
            self._validate_archive(staging)
            if destination.exists():
                destination.rmdir()
            staging.replace(destination)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise

        return {
            "status": "RESTORED_TO_NEW_DIRECTORY",
            "restore_path": str(destination),
            "project_count": verification["project_count"],
            "file_count": verification["file_count"],
            "live_archive_modified": False,
        }
